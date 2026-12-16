"""Windows inference adapters. The script, captions, music and final mix are shared with Mac."""
import gc
import hashlib
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps
from windows import brain

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "konten"
STYLES = {
    "2d": "Flat 2D editorial illustration, clear shapes, cinematic composition",
    "3d": "Expressive cinematic 3D scene, volumetric light, rich textures and depth",
    "realistis": "Realistic 35mm cinematic photography, natural lighting and authentic physical textures",
}


def log(message):
    print(str(message), flush=True)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    path = Path(path)
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def check_tools():
    for name in ("ffmpeg", "ffprobe"):
        if not shutil.which(name):
            raise RuntimeError(f"{name} tidak ditemukan. Jalankan install.cmd lagi.")
    for key, values in [("-encoders", ("libx264", "aac")), ("-filters", ("zoompan", "overlay", "loudnorm", "sidechaincompress"))]:
        listing = run(["ffmpeg", "-hide_banner", key])
        for required in values:
            if required not in listing:
                raise RuntimeError(f"FFmpeg tidak memiliki {required}. Pasang versi lengkap Gyan.FFmpeg.")


def run(args, timeout=3600):
    done = subprocess.run([str(arg) for arg in args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    if done.returncode:
        raise RuntimeError(f"{Path(args[0]).name} gagal ({done.returncode})\n{done.stderr[-900:]}")
    return done.stdout


def probe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path], 45))


def validate_movie(path, final=False, duration=None):
    data = probe(path)
    video = next((v for v in data["streams"] if v["codec_type"] == "video"), None)
    seconds = float(data["format"]["duration"])
    if not video or seconds <= 0.15 or video["codec_name"] != "h264":
        raise ValueError(f"Video rusak atau tidak lengkap: {path}")
    if final:
        audio = next((v for v in data["streams"] if v["codec_type"] == "audio"), None)
        if not audio or audio["codec_name"] != "aac" or (video["width"], video["height"]) != (1080, 1920):
            raise ValueError("Format ekspor tidak sesuai. Diperlukan 1080×1920 H.264 dengan audio AAC.")
        if video["r_frame_rate"] != "30/1" or abs(float(audio["duration"]) - float(video["duration"])) > 0.25:
            raise ValueError("Frame rate atau sinkronisasi suara tidak sesuai.")
        if not Path(path).with_suffix(".youtube.txt").is_file():
            raise ValueError("Metadata YouTube tidak ditemukan.")
    if duration and abs(seconds - duration) > 0.25:
        raise ValueError(f"Durasi MP4 {seconds:.2f} detik berbeda dari target {duration}.")
    return Path(path)


def valid_clip(path):
    try:
        return Path(path).is_file() and bool(validate_movie(path))
    except (ValueError, KeyError, RuntimeError, OSError):
        return False


def valid_image(path):
    try:
        with Image.open(path) as im:
            im.verify()
        return True
    except (ValueError, OSError, SyntaxError):
        return False


def _clear_cuda():
    gc.collect()
    if "torch" in sys.modules:
        import torch
        if torch.cuda.is_initialized():
            torch.cuda.empty_cache()


def project_dir(root, mode, text, options):
    title = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", text)
    title = " ".join(title.split())[:32].strip(" .") or "Proyek"
    raw = json.dumps([text, mode, options], sort_keys=True, ensure_ascii=False).encode()
    key = hashlib.sha256(raw).hexdigest()[:12]
    return Path(root) / mode / f"{title}_{key}"


def _windows_sapi(text, destination, settings, gender):
    import win32com.client
    voice = win32com.client.Dispatch("SAPI.SpVoice")
    stream = win32com.client.Dispatch("SAPI.SpFileStream")
    voices = voice.GetVoices()
    if not voices.Count:
        raise RuntimeError("Pasang suara Windows terlebih dahulu.")
    def rank(v):
        def value(name):
            try:
                return v.GetAttribute(name).lower()
            except Exception:
                return ""
        return (v.Id == settings.get("sapi_voice_id"), "421" in value("Language"), value("Gender") == gender)
    voice.Voice = max([voices.Item(i) for i in range(voices.Count)], key=rank)
    stream.Open(str(destination), 3, False)
    try:
        voice.AudioOutputStream = stream
        voice.Speak(text, 16)  # SVSFIsNotXML
    finally:
        stream.Close()


def _voice_studio(text, destination, settings):
    base = str(settings.get("tts_base_url", "http://127.0.0.1:3900")).rstrip("/")
    model = str(settings.get("tts_model", "omnivoice")).strip() or "omnivoice"
    voice = str(settings.get("voice_profile", "")).strip()
    if not voice:
        raise ValueError("Isi VoiceStudio profile ID di Pengaturan, atau pilih suara Windows lokal.")
    body = json.dumps({
        "model": model,
        "voice": voice,
        "input": text,
        "response_format": "wav",
    }).encode("utf-8")
    request = urllib.request.Request(
        f"{base}/v1/audio/speech", data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            destination.write_bytes(response.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"VoiceStudio gagal membuat suara: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError("VoiceStudio tidak ditemukan di localhost:3900. Jalankan aplikasinya dulu.") from exc


def _make_audio(project, settings, target=None, speaker=None):
    from konten.lafal import lafal
    scenes = read(project / "naskah.json")["adegan"]
    if not scenes:
        raise ValueError("Naskah kosong.")
    out = project / "suara"
    takes = out / "takes"
    takes.mkdir(parents=True, exist_ok=True)
    lengths = []
    source = out / "raw.wav"
    with wave.open(str(source), "wb") as result:
        result.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        for i, scene in enumerate(scenes, 1):
            text = lafal(scene["narasi"].strip())
            gender = scene.get("gender", "female")
            key = f"s{i:02d}"
            dest = takes / (key + ".wav")
            log(f"[2/5] Suara {i}/{len(scenes)} · {scene.get('tokoh', 'Narator')}")
            if not dest.exists():
                raw = takes / (key + "_raw.wav")
                raw.unlink(missing_ok=True)
                if speaker:
                    speaker(text, raw, gender)
                elif settings.get("tts_backend") == "voicestudio":
                    voice = settings.get("voice_" + gender) or settings.get("voice_profile")
                    _voice_studio(text, raw, dict(settings, voice_profile=voice or ""))
                else:
                    _windows_sapi(text, raw, settings, gender)
                tmp = takes / (key + ".pending.wav")
                run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-ar", 48000, "-ac", 1, "-c:a", "pcm_s16le", tmp])
                with wave.open(str(tmp), "rb") as w:
                    if w.getnframes() < 2400:
                        raise ValueError(f"Suara adegan {i} kosong.")
                tmp.replace(dest)
                raw.unlink(missing_ok=True)
            with wave.open(str(dest), "rb") as w:
                samples = w.readframes(w.getnframes())
            if not any(samples):
                dest.unlink(missing_ok=True)
                raise ValueError(f"Suara adegan {i} hening. Cek profil suara lalu coba lagi.")
            result.writeframes(samples)
            lengths.append(len(samples) / 96000)
            if i < len(scenes):
                result.writeframes(b"\0" * (21600 * 2))
    raw_seconds = sum(lengths) + 0.45 * (len(scenes) - 1)
    spoken = target - 1.8 if target else raw_seconds
    rate = raw_seconds / spoken
    filters = []
    while rate < 0.5:
        filters.append("atempo=0.5")
        rate *= 2
    while rate > 2:
        filters.append("atempo=2")
        rate /= 2
    filters.extend([f"atempo={rate:.8f}", f"apad=whole_dur={spoken:.6f}", f"atrim=duration={spoken:.6f}"])
    run(["ffmpeg", "-v", "error", "-y", "-i", source, "-af", ",".join(filters), "-ar", 48000, out / "narasi.wav"])
    source.unlink(missing_ok=True)
    timing, words, t = [], {}, 0
    for i, (scene, duration) in enumerate(zip(scenes, lengths), 1):
        key = f"s{i:02d}"
        start, end = t * spoken / raw_seconds, (t + duration) * spoken / raw_seconds
        narration = scene["narasi"]
        text = lafal(narration)
        timing.append(dict(key=key, mulai=start, selesai=end, teks=narration, ucapan=text))
        parts = text.split()
        words[key] = [[word, start + (end-start)*j/len(parts), start + (end-start)*(j+1)/len(parts)]
                      for j, word in enumerate(parts)]
        t += duration + 0.45
    write(out / "adegan.json", timing)
    write(out / "kata.json", words)


def _image_pipeline(profile, flux_dir="", cuda=True):
    import torch
    from diffusers import DiffusionPipeline
    gpu = cuda and torch.cuda.is_available()
    dtype = torch.float16 if gpu else torch.float32
    model = "stabilityai/stable-diffusion-xl-base-1.0" if profile == "standard" else "stabilityai/sdxl-turbo"
    options = {"use_safetensors": True}
    if flux_dir:
        model = flux_dir
        options["local_files_only"] = True
        dtype = torch.bfloat16 if gpu and torch.cuda.is_bf16_supported() else torch.float32
    elif gpu:
        options["variant"] = "fp16"
    log(f"[3/5] Model gambar · {model}")
    pipe = DiffusionPipeline.from_pretrained(model, torch_dtype=dtype, **options)
    if gpu:
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cpu")
    if hasattr(pipe, "enable_vae_tiling"):
        pipe.enable_vae_tiling()
    return pipe


def generate_images(tasks, settings, aspect="tegak"):
    todo = [(text, path) for text, path in tasks if not valid_image(path)]
    if not todo:
        return
    profile = settings["profile"]
    flux = settings.get("flux_dir", "")
    large = profile == "standard" or flux
    dims = (768, 1344) if large else (504, 896)
    w, h = {"kotak": (1024, 1024) if large else (640, 640), "mendatar": dims[::-1]}.get(aspect, dims)
    pipe = _image_pipeline(profile, flux, settings.get("cuda", True))
    try:
        for i, (text, path) in enumerate(todo, 1):
            log(f"[3/5] Gambar {i}/{len(todo)}")
            path.parent.mkdir(parents=True, exist_ok=True)
            prompt = f"{STYLES[settings['visual_style']]}. {text}. No lettering or watermark."
            steps, guidance = (24, 5.0) if profile == "standard" and not flux else (4, 0.0)
            result = pipe(prompt=prompt, width=w, height=h, num_inference_steps=steps, guidance_scale=guidance)
            if not result.images or result.images[0] is None:
                raise RuntimeError(f"Gambar {i} tidak dihasilkan. Ubah deskripsi lalu ulangi.")
            tmp = path.with_suffix(".partial")
            result.images[0].save(tmp, format="PNG")
            tmp.replace(path)
            del result
    finally:
        del pipe
        _clear_cuda()


def upscale_image_file(image_path, destination):
    with Image.open(image_path) as image:
        im = ImageOps.exif_transpose(image).convert("RGB")
        up = im.resize((im.width*2, im.height*2), Image.Resampling.LANCZOS)
        up.filter(ImageFilter.UnsharpMask(radius=1.4, percent=125, threshold=2)).save(destination, format="PNG")
    return destination


def motion_pipe(settings):
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("Video AI memerlukan CUDA. Pilih Cepat untuk memakai gerak kamera.")
    if settings.get("ltx_dir"):
        from diffusers import LTX2ImageToVideoPipeline
        pipe = LTX2ImageToVideoPipeline.from_pretrained(settings["ltx_dir"], torch_dtype=torch.bfloat16, local_files_only=True)
        pipe.vae.enable_tiling()
    else:
        from diffusers import StableVideoDiffusionPipeline
        pipe = StableVideoDiffusionPipeline.from_pretrained("stabilityai/stable-video-diffusion-img2vid-xt",
                                                            torch_dtype=torch.float16, variant="fp16")
        pipe.unet.enable_forward_chunking()
    pipe.enable_model_cpu_offload()
    return pipe


def animate(pipe, src, out, seconds, settings, prompt=""):
    from PIL import ImageOps
    with Image.open(src) as original:
        im = ImageOps.exif_transpose(original).convert("RGB")
    low = settings["profile"] == "lite" and not settings.get("ltx_dir")
    size = (384, 672) if low else (576, 1024)
    if im.width > im.height:
        size = size[::-1]
    if im.width == im.height:
        size = (512, 512) if low else (768, 768)
    image = ImageOps.fit(im, size, Image.Resampling.LANCZOS)
    tmp = out.with_suffix(".pending.mp4")
    if pipe is None:
        with tempfile.TemporaryDirectory(dir=out.parent) as temp:
            base = Path(temp) / "still.png"
            image.save(base)
            count = seconds * 24
            vf = f"scale=iw*2:ih*2,zoompan=z='1+0.1*on/{count}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={count}:s={size[0]}x{size[1]}:fps=24"
            run(["ffmpeg", "-v", "error", "-y", "-i", base, "-vf", vf, "-frames:v", count, "-c:v", "libx264", "-pix_fmt", "yuv420p", tmp])
    else:
        if settings.get("ltx_dir"):
            frames = pipe(image=image, prompt=prompt, width=size[0], height=size[1], num_frames=seconds*24+1,
                          frame_rate=24.0, output_type="pil", return_dict=False)[0][0]
        else:
            frames = pipe(image, width=size[0], height=size[1], num_frames=14 if low else 25,
                          decode_chunk_size=1 if low else 4, motion_bucket_id=120, noise_aug_strength=0.02).frames[0]
        with tempfile.TemporaryDirectory(dir=out.parent) as temp:
            for i, frame in enumerate(frames):
                frame.save(Path(temp) / f"{i:04d}.png")
            run(["ffmpeg", "-v", "error", "-y", "-framerate", f"{len(frames)}/{seconds}", "-i",
                 Path(temp) / "%04d.png", "-vf", "fps=24", "-c:v", "libx264", "-pix_fmt", "yuv420p", tmp])
    validate_movie(tmp, duration=seconds)
    tmp.replace(out)
    return out


def assemble(project, target):
    env = dict(os.environ, DURASI_TARGET=str(target), MODE_NASKAH=read(project / "naskah.json").get("mode", "edukasi"))
    log("[5/5] Merakit video, takarir, musik dan metadata")
    subprocess.run([sys.executable, "-X", "utf8", "-u", str(CONTENT_DIR / "rakit.py"), str(project)],
                   env=env, check=True)
    movies = sorted(project.glob("*.mp4"), key=lambda path: path.stat().st_mtime_ns)
    if not movies:
        raise RuntimeError("MP4 tidak ditemukan.")
    return validate_movie(movies[-1], final=True, duration=target)


def complete(path):
    try:
        folder = Path(path)
        proof = read(folder / "selesai.json")
        return validate_movie(folder / proof["file"], final=True, duration=proof["duration"])
    except (ValueError, KeyError, RuntimeError, OSError, subprocess.SubprocessError):
        return None


def render_project(project, settings, target):
    project = Path(project)
    cached = complete(project)
    if cached:
        warning = read(project / "selesai.json").get("warning")
        if warning:
            log(warning)
        log(f"Hasil terverifikasi · {cached.name}")
        return cached
    script = read(project / "naskah.json")
    log("@script " + json.dumps(script, ensure_ascii=False))
    _make_audio(project, settings, target)
    images = [(a["gambar"], project / "adegan" / f"s{i:02d}.png") for i, a in enumerate(script["adegan"], 1)]
    generate_images(images, settings)
    clips = project / "klip"
    clips.mkdir(exist_ok=True)
    status = {}
    warning = ""
    if settings.get("motion_mode") == "ai":
        log("[4/5] Memuat model video")
        pipe = None
        try:
            for i, (_, src) in enumerate(images, 1):
                dst = clips / f"{src.stem}.mp4"
                log(f"[4/5] Klip {i}/{len(images)}")
                if not valid_clip(dst):
                    if pipe is None:
                        pipe = motion_pipe(settings)
                    animate(pipe, src, dst, 5, settings, script["adegan"][i-1]["gerak"])
                status[src.stem] = {"ok": True}
        except Exception as error:
            if not settings.get("allow_zoom", True):
                raise
            warning = f"PERINGATAN · Video AI gagal. {len(images)-len(status)} adegan memakai zoom."
            log(f"{warning} {error}")
        finally:
            del pipe
            _clear_cuda()
    else:
        log("[4/5] Gerak kamera")
    write(clips / "status.json", status)
    movie = assemble(project, target)
    write(project / "selesai.json", dict(file=movie.name, duration=target, clips=len(status), warning=warning))
    return movie


def run_pipeline(topic, output_root, settings, callback=None):
    """Run in a separate worker process so model imports and argv never alter the UI."""
    mode = settings["mode"]
    target = int(settings.get("seconds", 30)) if mode == "film" else (60 if mode == "series" else 55)
    key = {k: v for k, v in settings.items() if k not in ("lang", "hardware", "output_root", "cuda")}
    for field in ("source",):
        if settings.get(field):
            key["source_stamp"] = Path(settings[field]).stat().st_mtime_ns
    if mode == "perbesar":
        key["stamps"] = [Path(path).stat().st_mtime_ns for path in settings["files"]]
    project = project_dir(output_root, mode, topic, key)
    project.mkdir(parents=True, exist_ok=True)
    log("@project " + str(project))
    if mode == "perbesar":
        for i, path in enumerate(settings["files"], 1):
            log(f"[1/1] Perbesar {i}/{len(settings['files'])}")
            result = upscale_image_file(path, project / f"{i:02d}_{Path(path).stem[:42]}_2x.png")
        return result
    if mode == "gambar":
        tasks = [(topic, project / f"gambar_{i}.png") for i in range(1, int(settings.get("count", 1)) + 1)]
        generate_images(tasks, settings, settings.get("aspect", "tegak"))
        return tasks[0][1]
    check_tools()
    if mode == "video":
        source = Path(settings["source"])
        result = project / "video.mp4"
        seconds = int(settings.get("seconds", 4))
        if settings.get("motion_mode") == "ai":
            try:
                log("[1/2] Memuat model video")
                return animate(motion_pipe(settings), source, result, seconds, settings, topic)
            except Exception as error:
                if not settings.get("allow_zoom", True):
                    raise
                log(f"PERINGATAN · Video AI gagal. Menggunakan zoom. {error}")
        log("[2/2] Gerak kamera")
        return animate(None, source, result, seconds, settings, topic)

    os.environ.update(MODE_NASKAH="film" if mode in ("film", "series") else "edukasi",
                      DURASI_TARGET=str(target), ADEGAN="4" if target == 30 else "8",
                      TOTAL_PART=str(settings.get("parts", 30)), GAYA_VISUAL=settings["visual_style"],
                      RIXSUN_OLLAMA_MODEL=settings["brain_model"], RIXSUN_PROFILE=settings["profile"])
    sys.modules["otak"] = brain
    sys.path.insert(0, str(CONTENT_DIR))
    log("[1/5] Menyiapkan naskah")
    def render(folder, duration):
        if mode == "reverse":
            write(Path(folder) / "target.json", {"duration": duration})
        return render_project(Path(folder), settings, duration)
    if mode == "reverse":
        if (movie := complete(project)):
            return movie
        if (project / "naskah.json").exists() and (project / "target.json").exists():
            return render(project, read(project / "target.json")["duration"])
    if mode in ("series", "reverse"):
        sys.argv = [mode, str(project), settings["visual_style"], settings["motion_mode"], settings.get("source") or topic]
        if mode == "series":
            import series_runner
            series_runner.main(render=render, completed=complete)
            results = [complete(project / f"Part_{n:02d}") for n in range(1, int(settings["parts"]) + 1)]
            if not all(results):
                raise RuntimeError("Belum semua episode terverifikasi. Jalankan ulang untuk melanjutkan.")
            return results[-1]
        import reverse_runner
        return reverse_runner.main(render=render)
    if not (project / "naskah.json").is_file():
        script = CONTENT_DIR / "naskah.py"
        sys.argv = [str(script), str(project), topic]
        try:
            runpy.run_path(str(script), run_name="__main__")
        finally:
            brain.Otak().unload()
    return render(project, target)


def main():
    job = json.load(sys.stdin)
    settings = job["settings"]
    root = Path(settings["output_root"])
    root.mkdir(exist_ok=True, parents=True)
    if shutil.disk_usage(root).free < 1024**3:
        raise RuntimeError("Ruang kosong kurang dari 1 GB. Kosongkan penyimpanan sebelum melanjutkan.")
    result = run_pipeline(job["text"], root, settings)
    if not result or not Path(result).is_file():
        raise RuntimeError("Hasil belum tersimpan.")
    log("@result " + str(result))


if __name__ == "__main__":
    main()
