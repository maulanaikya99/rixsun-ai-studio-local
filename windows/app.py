"""Desktop shell. The media server only exposes files explicitly registered by this session."""
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import tempfile
import subprocess
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from windows.hardware import detect

UI = ROOT / "windows" / "ui"
APPDATA = Path(os.environ.get("APPDATA", Path.home())) / "RIXSUN AI Studio"
CONFIG = APPDATA / "config.json"
DEFAULT_OUTPUT = Path.home() / "Videos" / "RIXSUN AI Studio"
PHOTOS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".avif", ".heic", ".heif", ".tif", ".tiff"}
MOVIES = {".mp4", ".m4v", ".mov", ".webm", ".mpg", ".mpeg", ".mkv", ".avi"}
MODES = ("film", "series", "reverse", "konten", "gambar", "video", "perbesar")
HIDDEN = {"_rakit", "_ref", "takes", ".venv", "node_modules", "__pycache__"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def load_json(file, default):
    try:
        return file_as_json(file)
    except (OSError, ValueError):
        return default


def file_as_json(file):
    return json.loads(Path(file).read_text(encoding="utf-8-sig"))


def read_settings(hw):
    cfg = dict(profile="auto", brain_model="auto", output_root=str(DEFAULT_OUTPUT), lang="id",
               tts_backend="sapi", tts_base_url="http://127.0.0.1:3900", voice_profile="", voice_male="",
               voice_female="", tts_model="omnivoice", allow_zoom=True, flux_dir="", ltx_dir="")
    old = load_json(CONFIG, {})
    if isinstance(old, dict):
        cfg.update({k: old[k] for k in cfg if k in old})
    return cfg


def resolved(cfg, hw):
    result = cfg.copy()
    for key in ("profile", "brain_model"):
        if cfg[key] == "auto":
            result[key] = hw[key]
    if result["profile"] == "standard" and hw["profile"] != "standard":
        result["profile"] = "lite"
    return result


def scan(root):
    if not root.is_dir():
        return []
    paths = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in HIDDEN and not (Path(folder)/d).is_symlink()
                   and not getattr(Path(folder)/d, "is_junction", lambda: False)()]
        for name in files:
            path = Path(folder) / name
            if path.suffix.lower() not in PHOTOS | MOVIES or name.startswith(".") or ".pending." in name:
                continue
            try:
                if not path.is_symlink() and path.stat().st_size and path.resolve().is_relative_to(root.resolve()):
                    paths.append((path.stat().st_mtime_ns, path))
            except OSError:
                continue
    return [p for _, p in sorted(paths, reverse=True)]


class Library:
    def __init__(self):
        self.paths = {}
        self.keys = {}
        self.lock = threading.Lock()

    def register(self, path):
        with self.lock:
            if path not in self.keys:
                self.keys[path] = secrets.token_hex(16)
                self.paths[self.keys[path]] = path
            return self.keys[path]

    def item(self, path, root=None):
        category, folder = "", path.parent
        if root and path.is_relative_to(root):
            parts = path.relative_to(root).parts
            if len(parts) >= 3 and parts[0] in MODES:
                category = parts[0]
                folder = root / parts[0] / parts[1]
            elif len(parts) > 1:
                folder = root / parts[0]
        key = self.register(path)
        return dict(key=key, src="media/" + key, name=path.name, kind="video" if path.suffix.lower() in MOVIES else "photo",
                    group=self.register(folder), project=folder.name, category=category,
                    location=path.parent.name, final=path.parent == folder or path.parent.name.startswith("Part_"))


class Files(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            return self.send_error(403)
        path = urlsplit(self.path).path
        if not path.startswith(self.server.prefix):
            return self.send_error(404)
        part = path[len(self.server.prefix):] or "index.html"
        if part in ("index.html", "studio.css", "studio.js", "panorama.png"):
            file = UI / part
        elif part.startswith("media/"):
            file = self.server.library.paths.get(part[6:])
            if not file or file.suffix.lower() not in MOVIES | PHOTOS | {".wav"} or file.is_symlink():
                return self.send_error(404)
        else:
            return self.send_error(404)
        try:
            stream = file.open("rb")
        except OSError:
            return self.send_error(404)
        with stream:
            size = os.fstat(stream.fileno()).st_size
            start, end = 0, size - 1
            header = self.headers.get("Range")
            if header:
                m = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
                if not m or not any(m.groups()):
                    return self.send_error(416)
                a, b = m.groups()
                start = int(a) if a else max(0, size - int(b))
                if b and a:
                    end = min(end, int(b))
                if not 0 <= start <= end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
            self.send_response(206 if header else 200)
            if header:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end-start+1))
            mime = {".js":"text/javascript", ".css":"text/css", ".mp4":"video/mp4", ".m4v":"video/mp4", ".wav":"audio/wav"}
            self.send_header("Content-Type", mime.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] or "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            if self.command == "HEAD":
                return
            stream.seek(start)
            left = end-start+1
            try:
                while left > 0:
                    data = stream.read(min(left, 256*1024))
                    if not data:
                        break
                    self.wfile.write(data)
                    left -= len(data)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass


def serve(library):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Files)
    server.prefix = "/" + secrets.token_urlsafe(24) + "/"
    server.library = library
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Studio:
    def __init__(self, library, hardware):
        self._library = library
        self._hw = hardware
        self._cfg = read_settings(hardware)
        self._busy = threading.Lock()
        self._proc = None
        self._cancel = threading.Event()
        self._status = {"busy":False}
        self._selected = {}
        self._window = None
        self._preview_lock = threading.Lock()
        self._preview_cache = None

    def preview(self, key):
        """Convert a registered local file only after WebView2 reports a decoding error."""
        path = self._library.paths[key]
        ext = path.suffix.lower()
        if ext not in PHOTOS | MOVIES or path.is_symlink() or not path.is_file():
            raise ValueError("Berkas media tidak tersedia.")
        with self._preview_lock:
            if self._preview_cache is None:
                self._preview_cache = tempfile.TemporaryDirectory(prefix="rixsun-", ignore_cleanup_errors=True)
            video = ext in MOVIES
            folder = Path(self._preview_cache.name)
            dest = folder / (key + "-" + str(path.stat().st_mtime_ns) + (".mp4" if video else ".png"))
            if not dest.is_file():
                tmp = dest.with_suffix(".partial" + dest.suffix)
                cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file,pipe",
                       "-format_whitelist", "mov,matroska,webm,avi,mpeg,mpegts,image2,png_pipe,jpeg_pipe,tiff_pipe,webp_pipe,bmp_pipe,gif",
                       "-i", str(path), "-map", "0:v:0", "-map_metadata", "-1"]
                if video:
                    cmd += ["-map","0:a:0?", "-vf","scale=w='min(1920,iw)':h='min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
                            "-c:v","libx264","-threads","2","-preset","veryfast","-pix_fmt","yuv420p",
                            "-c:a","aac","-movflags","+faststart"]
                else:
                    cmd += ["-frames:v","1","-update","1"]
                try:
                    subprocess.run(cmd + [str(tmp)], creationflags=NO_WINDOW, check=True, timeout=600,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                    if not tmp.stat().st_size:
                        raise ValueError("Pratinjau kosong.")
                    tmp.replace(dest)
                except (OSError, subprocess.SubprocessError) as exc:
                    raise ValueError("Format ini gagal dibaca oleh pemutar dan FFmpeg.") from exc
                finally:
                    tmp.unlink(missing_ok=True)
            return "media/" + self._library.register(dest)

    def _cleanup(self):
        if self._preview_cache:
            self._preview_cache.cleanup()

    def info(self):
        return dict(config=self._cfg, hardware=self._hw, effective=resolved(self._cfg, self._hw))

    def save(self, changes):
        cfg = {**self._cfg, **{k: v for k,v in changes.items() if k in self._cfg}}
        if cfg["profile"] not in ("auto", "standard", "lite") or cfg["brain_model"] not in ("auto","gemma3:4b","gemma3:12b"):
            raise ValueError("Profil atau model tidak didukung.")
        if cfg["tts_backend"] not in ("sapi","voicestudio") or not re.fullmatch(r"https?://(localhost|127\.0\.0\.1)(:\d+)?/?", cfg["tts_base_url"]):
            raise ValueError("VoiceStudio harus berjalan di localhost.")
        folder = Path(cfg["output_root"]).expanduser()
        if not folder.is_absolute() or folder == Path(folder.anchor):
            raise ValueError("Pilih subfolder keluaran.")
        folder.mkdir(parents=True, exist_ok=True)
        APPDATA.mkdir(parents=True, exist_ok=True)
        previous = load_json(CONFIG, {})
        if not isinstance(previous, dict):
            previous = {}
        temp = CONFIG.with_suffix(".new")
        temp.write_text(json.dumps({**previous, **cfg}, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(CONFIG)
        self._cfg = cfg
        return self.info()

    def gallery(self):
        root = Path(self._cfg["output_root"]).expanduser()
        return [self._library.item(path, root) for path in scan(root)]

    def details(self, key):
        path = self._library.paths[key]
        if path not in self._library.keys or not path.is_file():
            return {}
        folder = path.parent
        if folder.name in ("klip", "adegan", "suara"):
            folder = folder.parent
        if not folder.is_relative_to(Path(self._cfg["output_root"]).expanduser()):
            return {}
        audio = folder / "suara" / "narasi.wav"
        meta = path.with_suffix(".youtube.txt")
        if not meta.exists():
            meta = next(folder.glob("*.youtube.txt"), None)
        proof = load_json(folder/"selesai.json", {})
        return dict(script=load_json(folder/"naskah.json", {}), warning=proof.get("warning","") if isinstance(proof,dict) else "",
                    audio=("media/"+self._library.register(audio)) if audio.is_file() and not audio.is_symlink() else "",
                    caption=meta.read_text(encoding="utf-8",errors="replace") if meta and not meta.is_symlink() else "")

    def pick(self, kind):
        import webview
        folder = kind in ("output_root", "flux_dir", "ltx_dir")
        patterns = {"series":"*.mp4;*.mov;*.m4v;*.txt;*.wav;*.mp3","reverse":"*.mp4;*.mov;*.m4v;*.wav;*.mp3",
                    "gallery":";".join("*"+ext for ext in sorted(PHOTOS | MOVIES))}
        options = {} if folder else {"file_types":("Media (" + patterns.get(kind,"*.png;*.jpg;*.jpeg;*.webp;*.bmp") + ")",)}
        selected = self._window.create_file_dialog(webview.FileDialog.FOLDER if folder else webview.FileDialog.OPEN,
                      allow_multiple=kind in ("perbesar","gallery"), **options)
        if not selected:
            return []
        if folder:
            return [selected[0]]
        files = [Path(v) for v in selected if Path(v).is_file()]
        self._selected[kind] = [str(path) for path in files]
        return [self._library.item(path) for path in files]

    def clear(self, kind):
        self._selected.pop(kind, None)

    def open_folder(self, key=""):
        path = self._library.paths[key].parent if key else Path(self._cfg["output_root"])
        path.mkdir(exist_ok=True, parents=True)
        os.startfile(str(path))

    def support(self):
        webbrowser.open("https://saweria.co/Rixsun")

    def fullscreen(self):
        self._window.toggle_fullscreen()

    def status(self):
        return self._status.copy()

    def stop(self):
        self._cancel.set()
        proc = self._proc
        if proc and proc.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=NO_WINDOW)
            else:
                proc.terminate()

    def start(self, form):
        mode = form["mode"]
        if mode not in MODES:
            raise ValueError("Mode tidak dikenal.")
        text = form.get("text","").strip()
        sources = self._selected.get(mode, [])
        if mode in ("video","perbesar") and not sources:
            raise ValueError("Pilih gambar sumber.")
        if not text and not sources:
            raise ValueError("Lengkapi masukan terlebih dahulu.")
        settings = resolved(self._cfg, self._hw)
        for field, values in {"visual_style":["2d","3d","realistis"], "motion_mode":["fast","ai"],
                              "parts":[10,20,30],"aspect":["tegak","mendatar","kotak"],"count":[1,2,3,4],
                              "seconds":[3,4,5] if mode=="video" else [30,55]}.items():
            if form.get(field) in values:
                settings[field] = form[field]
        settings.update(cuda=self._hw["cuda"], mode=mode,source=sources[0] if sources else "",files=sources)
        settings.setdefault("visual_style","realistis")
        settings.setdefault("motion_mode","fast")
        settings.setdefault("parts",30)
        if settings["motion_mode"] == "ai" and not self._hw["video_ai"]:
            raise ValueError("CUDA atau memori tidak cukup. Pilih gerak Cepat.")
        if not self._busy.acquire(blocking=False):
            raise RuntimeError("Produksi lain masih berjalan.")
        self._cancel.clear()
        self._status = dict(busy=True, stage=1, mode=mode, message="Menyiapkan…", warning="", script=None)
        job = dict(text=text or Path(sources[0]).stem, settings=settings)
        threading.Thread(target=self._work, args=(job,),daemon=True).start()
        return True

    def _work(self, job):
        result = None
        try:
            APPDATA.mkdir(parents=True, exist_ok=True)
            python = Path(sys.executable)
            if python.name.lower() == "pythonw.exe":
                python = python.with_name("python.exe")
            with (APPDATA / "proses.log").open("w",encoding="utf-8") as log:
                with subprocess.Popen([str(python), "-X", "utf8", "-u", "-m", "windows.pipeline"],
                                      cwd=ROOT, stdout=subprocess.PIPE, stdin=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, encoding="utf-8",errors="replace", creationflags=NO_WINDOW) as proc:
                    self._proc = proc
                    proc.stdin.write(json.dumps(job))
                    proc.stdin.close()
                    if self._cancel.is_set():
                        self.stop()
                    for line in proc.stdout:
                        line = line.strip()
                        if not line:
                            continue
                        log.write(line+"\n")
                        log.flush()
                        if line.startswith("@script "):
                            self._status.update(script=json.loads(line[8:]))
                        elif line.startswith("@result "):
                            result = Path(line[8:])
                        elif line.startswith("SERIES_PART="):
                            self._status.update(part=line.split("=",1)[1], stage=1, script=None)
                        else:
                            if line.startswith("PERINGATAN"):
                                self._status.update(warning=line)
                            match = re.match(r"\[(\d+)/(\d+)\]",line)
                            if match:
                                self._status.update(stage=int(match[1]),total=int(match[2]))
                            self._status.update(message=line[-400:])
                    if not self._cancel.is_set() and (proc.wait()!=0 or not result or not result.exists()):
                        raise RuntimeError(self._status["message"])
                if self._cancel.is_set():
                    self._status.update(message="Produksi dihentikan.", cancelled=True)
                else:
                    self._status.update(message="Selesai",result=self._library.item(result,Path(job["settings"]["output_root"])))
        except Exception as error:
            self._status.update(error=str(error),message=str(error))
        finally:
            self._proc = None
            self._status.update(busy=False)
            self._busy.release()


def main():
    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Rixsun.AIStudio.Local")
    import webview
    library = Library()
    api = Studio(library, detect())
    server = serve(library)
    try:
        address = f"http://127.0.0.1:{server.server_port}{server.prefix}"
        win = webview.create_window("RIXSUN AI Studio Local", address, js_api=api, width=1230, height=790,
                                    min_size=(980,650), background_color="#0e0f12")
        api._window = win
        win.events.closed += api.stop
        webview.start(gui="edgechromium", private_mode=True,
                      icon=str(Path(__file__).with_name("Rixsun.ico")))
    finally:
        server.shutdown()
        server.server_close()
        api._cleanup()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        APPDATA.mkdir(exist_ok=True,parents=True)
        (APPDATA / "startup.log").write_text(traceback.format_exc(),encoding="utf-8")
        if os.name=="nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"Periksa WebView2 dan instalasi. Log ada di {APPDATA / 'startup.log'}", "RIXSUN", 16)
        raise
