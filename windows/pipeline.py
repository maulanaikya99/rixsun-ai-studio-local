"""Windows YouTube Shorts & AI Studio pipeline (RTX 3060 6GB/12GB CUDA optimized)."""
import gc
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import time
import types
import urllib.error
import urllib.request
from pathlib import Path
from PIL import Image, ImageFilter

from windows.brain import Otak, PILIHAN


def resource_path(relative):
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return root / relative


CONTENT_DIR = resource_path("konten")

STYLE_PRESETS = {
    "2d": (
        "Flat 2D vector motion graphic illustration, bold simple geometric shapes, clean icons and infographic elements, "
        "smooth color gradient background in deep blue and teal with bright orange and yellow accents, minimal, "
        "no people, no photorealism, not a 3D render, no depth of field, sharp edges"
    ),
    "3d": (
        "High-end 3D Pixar-style animated render, expressive 3D characters, detailed cozy modern environment, "
        "volumetric cinematic studio lighting, Octane render, Unreal Engine 5 aesthetic, vibrant rich textures, depth of field"
    ),
    "realistis": (
        "Candid realistic photograph, natural authentic Indonesian people and environment, shot on 35mm f/1.8 lens, "
        "natural daylight, sharp focus, realistic skin texture, cinematic color grading, photorealistic"
    ),
}


def _emit(message, callback=None):
    if callback:
        callback(message)
    else:
        print(message, flush=True)


def detect_vram_gb():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return 0
    try:
        result = subprocess.run(
            [exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            check=True, capture_output=True, text=True, errors="replace", timeout=10,
        )
        values = [int(line.strip()) for line in result.stdout.splitlines() if line.strip().isdigit()]
        return max(values, default=0) // 1024
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0


def _clear_cuda():
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def _run_naskah(project, topic, profile, brain_model, visual_style, callback):
    script = CONTENT_DIR / "naskah.py"
    if not script.exists():
        raise FileNotFoundError(f"Skrip naskah tidak ditemukan: {script}")
    fake = types.ModuleType("otak")
    fake.Otak = Otak
    fake.PILIHAN = PILIHAN
    previous = sys.modules.get("otak")
    sys.modules["otak"] = fake
    old_argv = sys.argv[:]
    old_env = {k: os.environ.get(k) for k in ("RIXSUN_PROFILE", "RIXSUN_OLLAMA_MODEL", "GAYA_VISUAL")}
    os.environ["RIXSUN_PROFILE"] = profile
    os.environ["RIXSUN_OLLAMA_MODEL"] = brain_model
    os.environ["GAYA_VISUAL"] = visual_style
    if str(CONTENT_DIR) not in sys.path:
        sys.path.insert(0, str(CONTENT_DIR))
    sys.argv = [str(script), str(project), topic]
    try:
        _emit(f"[1/5] Menulis naskah & riset (gaya: {visual_style})...", callback)
        runpy.run_path(str(script), run_name="__main__")
    finally:
        Otak().unload()
        sys.argv = old_argv
        if previous is None:
            sys.modules.pop("otak", None)
        else:
            sys.modules["otak"] = previous
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _seconds(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True, errors="replace",
    )
    return float(result.stdout.strip())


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


def _windows_sapi(text, destination, settings):
    try:
        import pyttsx3
    except ImportError as exc:
        raise RuntimeError("Windows SAPI belum siap. Jalankan kembali install.cmd.") from exc
    engine = pyttsx3.init()
    engine.setProperty("rate", int(settings.get("sapi_rate", 165)))
    voice_id = str(settings.get("sapi_voice_id", "")).strip()
    if voice_id:
        engine.setProperty("voice", voice_id)
    engine.save_to_file(text, str(destination))
    engine.runAndWait()
    engine.stop()
    if not destination.exists() or destination.stat().st_size < 1000:
        raise RuntimeError("Windows tidak menghasilkan audio. Pasang voice Bahasa Indonesia di Pengaturan Windows.")


def _make_audio(project, settings, callback):
    data = json.loads((project / "naskah.json").read_text(encoding="utf-8"))
    scenes = data.get("adegan", [])
    if not scenes:
        raise ValueError("Naskah tidak berisi adegan.")
    out = project / "suara"
    takes = out / "takes"
    takes.mkdir(parents=True, exist_ok=True)
    backend = settings.get("tts_backend", "sapi")
    clips, durations = [], []
    for index, scene in enumerate(scenes, 1):
        text = str(scene.get("narasi", "")).strip()
        if not text:
            raise ValueError(f"Adegan {index} tidak memiliki narasi.")
        path = takes / f"s{index:02d}.wav"
        if not path.exists():
            _emit(f"[2/5] Narasi adegan {index}/{len(scenes)}...", callback)
            if backend == "voicestudio":
                _voice_studio(text, path, settings)
            else:
                _windows_sapi(text, path, settings)
        clips.append(path)
        durations.append(_seconds(path))

    silence = takes / "jeda.wav"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
        "-t", "0.45", "-c:a", "pcm_s16le", str(silence),
    ], check=True, capture_output=True)
    parts = []
    for index, clip in enumerate(clips):
        parts.append(clip)
        if index < len(clips) - 1:
            parts.append(silence)
    command = ["ffmpeg", "-v", "error", "-y"]
    for part in parts:
        command.extend(["-i", str(part)])
    labels = "".join(f"[{i}:a]" for i in range(len(parts)))
    graph = f"{labels}concat=n={len(parts)}:v=0:a=1[out]"
    narration = out / "narasi.wav"
    command.extend(["-filter_complex", graph, "-map", "[out]", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(narration)])
    subprocess.run(command, check=True, capture_output=True)

    adg, kata, t = [], {}, 0.0
    gap = 0.45
    for index, (scene, duration) in enumerate(zip(scenes, durations), 1):
        key = f"s{index:02d}"
        start, end = t, t + duration
        narration_text = str(scene.get("narasi", "")).strip()
        adg.append({"key": key, "mulai": round(start, 3), "selesai": round(end, 3),
                    "teks": narration_text, "ucapan": narration_text})
        words = narration_text.split()
        n = max(1, len(words))
        kata[key] = [[word, round(start + duration * i / n, 3), round(start + duration * (i + 1) / n, 3)]
                     for i, word in enumerate(words)]
        t = end + (gap if index < len(clips) else 0)
    (out / "adegan.json").write_text(json.dumps(adg, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "kata.json").write_text(json.dumps(kata, ensure_ascii=False, indent=2), encoding="utf-8")


def _image_pipeline(profile):
    import torch
    from diffusers import DiffusionPipeline

    is_cuda = torch.cuda.is_available()
    dtype = torch.float16 if is_cuda else torch.float32
    model_id = "stabilityai/stable-diffusion-xl-base-1.0" if profile == "standard" else "stabilityai/sdxl-turbo"
    options = {"torch_dtype": dtype, "use_safetensors": True}
    if is_cuda:
        options["variant"] = "fp16"
    pipeline = DiffusionPipeline.from_pretrained(model_id, **options)
    if is_cuda:
        pipeline.enable_model_cpu_offload()
    else:
        pipeline.to("cpu")
    pipeline.enable_attention_slicing()
    return pipeline, model_id


def _prompt(scene, visual_style="realistis"):
    style = STYLE_PRESETS.get(visual_style, STYLE_PRESETS["2d"])
    return f"{style}. {scene.get('gambar', '')}. Vertical 9:16 composition. No text, letters, logos, or watermark."


def _generate_images(project, profile, visual_style, callback):
    data = json.loads((project / "naskah.json").read_text(encoding="utf-8"))
    output = project / "adegan"
    output.mkdir(exist_ok=True)
    todo = [(index, scene) for index, scene in enumerate(data["adegan"], 1)
            if not (output / f"s{index:02d}.png").exists()]
    if not todo:
        _emit("Semua gambar adegan sudah ada, dilewati.", callback)
        return
    _emit(f"[3/5] Memuat model gambar lokal (gaya: {visual_style})...", callback)
    pipe, model_id = _image_pipeline(profile)
    _emit(f"Model gambar: {model_id}", callback)
    for index, scene in todo:
        _emit(f"Membuat gambar {index}/{len(data['adegan'])}: {scene.get('label', '')}", callback)
        steps, guidance = (24, 5.0) if profile == "standard" else (4, 0.0)
        width, height = (768, 1344) if profile == "standard" else (512, 768)
        result = pipe(prompt=_prompt(scene, visual_style), width=width, height=height,
                      num_inference_steps=steps, guidance_scale=guidance)
        result.images[0].save(output / f"s{index:02d}.png")
        del result
        _clear_cuda()
    del pipe
    _clear_cuda()


def generate_single_image(prompt, destination, profile="lite", arah="tegak", visual_style=None, callback=None):
    pipe, model_id = _image_pipeline(profile)
    _emit(f"Model gambar: {model_id}", callback)
    steps, guidance = (24, 5.0) if profile == "standard" else (4, 0.0)
    if arah == "mendatar":
        width, height = (1344, 768) if profile == "standard" else (768, 512)
    elif arah == "kotak":
        width, height = (1024, 1024) if profile == "standard" else (768, 768)
    else:
        width, height = (768, 1344) if profile == "standard" else (512, 768)
    full_prompt = f"{STYLE_PRESETS[visual_style]}. {prompt}" if visual_style in STYLE_PRESETS else prompt
    result = pipe(prompt=full_prompt, width=width, height=height,
                  num_inference_steps=steps, guidance_scale=guidance)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    result.images[0].save(destination)
    del result, pipe
    _clear_cuda()
    return destination


def _svd_pipeline():
    import torch
    from diffusers import StableVideoDiffusionPipeline

    if not torch.cuda.is_available():
        raise RuntimeError("GPU NVIDIA CUDA diperlukan untuk Video AI (Stable Video Diffusion).")
    model_id = "stabilityai/stable-video-diffusion-img2vid-xt"
    pipe = StableVideoDiffusionPipeline.from_pretrained(
        model_id, torch_dtype=torch.float16, variant="fp16"
    )
    pipe.enable_model_cpu_offload()
    if hasattr(pipe, "unet"):
        pipe.unet.enable_forward_chunking(chunk_size=1, dim=1)
    if hasattr(pipe, "vae") and hasattr(pipe.vae, "enable_slicing"):
        pipe.vae.enable_slicing()
    return pipe


def _save_frames_mp4(frames, destination, fps=6):
    tmp_dir = Path(destination).parent / f"_frames_{int(time.time() * 1000)}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        for idx, frame in enumerate(frames):
            frame.save(tmp_dir / f"f_{idx:04d}.png")
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-framerate", str(fps),
            "-i", str(tmp_dir / "f_%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(destination)
        ], check=True, capture_output=True)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def animate_image_to_video(image_path, destination, seconds=4, motion_bucket=120, callback=None):
    import torch
    src = Path(image_path)
    if not src.exists():
        raise FileNotFoundError(f"Gambar tidak ditemukan: {src}")
    im = Image.open(src).convert("RGB")
    w, h = im.size
    low_vram = 0 < detect_vram_gb() <= 6
    if h > w:
        tw, th = (384, 640) if low_vram else (576, 1024)
    elif w > h:
        tw, th = (640, 384) if low_vram else (1024, 576)
    else:
        tw, th = (512, 512) if low_vram else (768, 768)
    im_resized = im.resize((tw, th), Image.Resampling.LANCZOS)
    _emit(f"Memuat Stable Video Diffusion (RTX CUDA) untuk {src.name} ({tw}x{th})...", callback)
    pipe = _svd_pipeline()
    num_frames = 14 if low_vram else (25 if int(seconds) >= 4 else 14)
    fps = 6 if num_frames == 14 else 7
    frames = pipe(
        im_resized,
        num_frames=num_frames,
        decode_chunk_size=1 if low_vram else 4,
        motion_bucket_id=motion_bucket,
        noise_aug_strength=0.02,
        generator=torch.manual_seed(42),
    ).frames[0]
    dst = Path(destination)
    dst.parent.mkdir(parents=True, exist_ok=True)
    _save_frames_mp4(frames, dst, fps=fps)
    del frames, pipe
    _clear_cuda()
    return dst


def _generate_ai_clips(project, callback):
    import torch
    data = json.loads((project / "naskah.json").read_text(encoding="utf-8"))
    klip_dir = project / "klip"
    klip_dir.mkdir(exist_ok=True)
    status_path = klip_dir / "status.json"
    status = json.loads(status_path.read_text(encoding="utf-8")) if status_path.exists() else {}
    scenes = data.get("adegan", [])
    todo = [i for i in range(1, len(scenes) + 1) if not (status.get(f"s{i:02d}", {}).get("ok") and (klip_dir / f"s{i:02d}.mp4").exists())]
    if not todo:
        _emit("Semua klip Video AI sudah ada, dilewati.", callback)
        return
    low_vram = 0 < detect_vram_gb() <= 6
    tw, th = (384, 640) if low_vram else (576, 1024)
    n_frames = 14 if low_vram else 25
    fps_out = 6 if low_vram else 7
    _emit(f"[4/5] Memuat model Video AI (SVD {tw}x{th}, {n_frames} frame)...", callback)
    pipe = _svd_pipeline()
    for i in todo:
        key = f"s{i:02d}"
        src = project / "adegan" / f"{key}.png"
        out = klip_dir / f"{key}.mp4"
        _emit(f"Menganimasikan adegan {i}/{len(scenes)}...", callback)
        t0 = time.time()
        im = Image.open(src).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        frames = pipe(
            im,
            num_frames=n_frames,
            decode_chunk_size=1 if low_vram else 4,
            motion_bucket_id=120,
            noise_aug_strength=0.02,
            generator=torch.manual_seed(42 + i),
        ).frames[0]
        _save_frames_mp4(frames, out, fps=fps_out)
        del frames
        _clear_cuda()
        status[key] = {"ok": True, "detik": round(time.time() - t0), "frames": n_frames}
        status_path.write_text(json.dumps(status, indent=1), encoding="utf-8")
    del pipe
    _clear_cuda()


def upscale_image_file(image_path, destination=None, scale=2, callback=None):
    src = Path(image_path)
    if not src.exists():
        raise FileNotFoundError(f"File tidak ditemukan: {src}")
    dst = Path(destination) if destination else src.with_name(f"{src.stem}_{scale}x.png")
    _emit(f"Memperbesar gambar {scale}x: {src.name}...", callback)
    im = Image.open(src).convert("RGB")
    w, h = im.size
    up = im.resize((w * scale, h * scale), Image.Resampling.LANCZOS)
    up = up.filter(ImageFilter.UnsharpMask(radius=1.4, percent=125, threshold=2))
    dst.parent.mkdir(parents=True, exist_ok=True)
    up.save(dst, format="PNG")
    return dst


def _run_assembly(project, callback):
    script = CONTENT_DIR / "rakit.py"
    if str(CONTENT_DIR) not in sys.path:
        sys.path.insert(0, str(CONTENT_DIR))
    old_argv = sys.argv[:]
    old_font = os.environ.get("RIXSUN_FONT_PATH")
    os.environ["RIXSUN_FONT_PATH"] = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arialbd.ttf")
    sys.argv = [str(script), str(project)]
    try:
        _emit("[5/5] Merakit MP4 vertikal dengan subtitle, narasi, dan musik...", callback)
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exc:
        if exc.code not in (None, 0):
            raise RuntimeError(str(exc.code)) from exc
    finally:
        sys.argv = old_argv
        if old_font is None:
            os.environ.pop("RIXSUN_FONT_PATH", None)
        else:
            os.environ["RIXSUN_FONT_PATH"] = old_font


def run_pipeline(topic, output_root, settings=None, callback=None):
    settings = settings or {}
    profile = settings.get("profile", "lite")
    visual_style = settings.get("visual_style", "realistis")
    motion_mode = settings.get("motion_mode", "fast")
    brain_model = settings.get("brain_model", "gemma3:12b" if profile == "standard" else "gemma3:4b")
    safe = re.sub(r'[\/:*?"<>| -]+', " ", topic).strip()[:60] or "Konten"
    project = Path(output_root).expanduser() / safe
    project.mkdir(parents=True, exist_ok=True)
    log_path = project / "proses.log"

    def logged(message):
        with log_path.open("a", encoding="utf-8") as log:
            log.write(message + "
")
        _emit(message, callback)

    logged(f"Konten otomatis: {topic}")
    logged(f"Gaya: {visual_style} | Gerak: {motion_mode} | Profil: {profile} | Otak: {brain_model}")
    if not (project / "naskah.json").exists():
        _run_naskah(project, topic, profile, brain_model, visual_style, logged)
    else:
        logged("Naskah sudah ada, dipakai kembali.")
    if not (project / "suara" / "narasi.wav").exists():
        _make_audio(project, settings, logged)
    else:
        logged("Narasi sudah ada, dipakai kembali.")
    _generate_images(project, profile, visual_style, logged)
    if motion_mode == "ai":
        _generate_ai_clips(project, logged)
    else:
        logged("[4/5] Video AI dilewati (mode Cepat: gerak zoom kamera halus).")
    _run_assembly(project, logged)
    results = sorted(project.glob("*.mp4"), key=lambda item: item.stat().st_mtime, reverse=True)
    if not results:
        raise RuntimeError("Proses selesai tetapi MP4 tidak ditemukan.")
    logged(f"SELESAI: {results[0]}")
    return results[0]
