#!/usr/bin/env python3
import json, os, re, shutil, subprocess, sys, tempfile

def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)

def _ytdlp():
    if os.name == "nt":
        return [sys.executable, "-X", "utf8", "-m", "yt_dlp"]
    return [shutil.which("yt-dlp") or "/opt/homebrew/bin/yt-dlp"]

def ambil_info_youtube(url):
    if os.name != "nt" and not os.path.exists(_ytdlp()[0]):
        raise RuntimeError("yt-dlp belum terpasang. Jalankan: brew install yt-dlp")
    r = _run([*_ytdlp(), "--no-playlist", "--dump-json", url])
    if r.returncode != 0:
        raise RuntimeError(f"Gagal membaca info YouTube: {r.stderr.strip()[:200]}")
    info = json.loads(r.stdout.splitlines()[0])
    return {
        "title": info.get("title", "Video Referensi"),
        "duration": int(info.get("duration") or 60),
        "description": info.get("description", "")[:1500]
    }

def ambil_transkrip(sumber, work_dir):
    """Mengekstrak teks transkrip dari link YouTube atau file video/audio lokal."""
    os.makedirs(work_dir, exist_ok=True)
    if os.path.exists(sumber):
        dur = float(_run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", sumber]).stdout.strip() or 60)
        wav = os.path.join(work_dir, "ref_audio.wav")
        _run(["ffmpeg", "-y", "-i", sumber, "-ar", "16000", "-ac", "1", wav])
        teks = _whisper_transcribe(wav)
        return os.path.splitext(os.path.basename(sumber))[0], int(dur), teks

    if not re.match(r"^https?://(?:[a-z0-9-]+\.)*(?:youtube\.com|youtu\.be)/", sumber, re.I):
        raise ValueError("Gunakan tautan YouTube atau berkas lokal.")
    info = ambil_info_youtube(sumber)
    sub_tpl = os.path.join(work_dir, "sub")
    _run([*_ytdlp(), "--no-playlist", "--skip-download", "--write-auto-sub", "--write-sub",
          "--sub-lang", "id,en", "--sub-format", "vtt", "-o", sub_tpl, sumber])
    vtts = [os.path.join(work_dir, f) for f in os.listdir(work_dir) if f.endswith(".vtt")]
    if vtts:
        raw = open(vtts[0], encoding="utf-8", errors="ignore").read()
        lines = []
        for ln in raw.splitlines():
            ln = re.sub(r"<[^>]+>", "", ln).strip()
            if not ln or ln.startswith(("WEBVTT", "Kind:", "Language:")) or "-->" in ln or ln.isdigit():
                continue
            if not lines or lines[-1] != ln:
                lines.append(ln)
        teks = " ".join(lines)
        if len(teks.split()) >= 20:
            return info["title"], info["duration"], teks

    # Fallback: unduh audio saja dan transkrip dengan whisper lokal
    aud_tpl = os.path.join(work_dir, "yt_aud.%(ext)s")
    _run([*_ytdlp(), "--no-playlist", "-f", "bestaudio", "-o", aud_tpl, sumber])
    auds = [os.path.join(work_dir, f) for f in os.listdir(work_dir) if f.startswith("yt_aud.")]
    if not auds:
        raise RuntimeError("Gagal mengunduh audio referensi YouTube.")
    wav = os.path.join(work_dir, "ref_audio.wav")
    _run(["ffmpeg", "-y", "-i", auds[0], "-ar", "16000", "-ac", "1", wav])
    teks = _whisper_transcribe(wav)
    return info["title"], info["duration"], teks

def _whisper_transcribe(wav_path):
    if os.name == "nt":
        from faster_whisper import WhisperModel
        model = WhisperModel("small", device="cpu", compute_type="int8")
        parts, _ = model.transcribe(wav_path)
        return " ".join(part.text.strip() for part in parts)
    try:
        import mlx_whisper
        res = mlx_whisper.transcribe(wav_path, path_or_hf_repo="mlx-community/whisper-small-mlx")
        return (res.get("text") or "").strip()
    except Exception:
        pass
    wh = shutil.which("whisper") or "/opt/homebrew/bin/whisper"
    if os.path.exists(wh):
        out_dir = os.path.dirname(wav_path)
        _run([wh, wav_path, "--model", "small", "--output_format", "txt", "--output_dir", out_dir])
        txt = os.path.splitext(wav_path)[0] + ".txt"
        if os.path.exists(txt):
            return open(txt, encoding="utf-8", errors="ignore").read().strip()
    raise RuntimeError("Transkrip gagal: pastikan subtitle tersedia atau mlx_whisper terpasang.")
