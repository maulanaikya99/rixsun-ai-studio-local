"""Windows adapter for the local Ollama API used by konten/naskah.py."""
import json
import os
import urllib.error
import urllib.request

PILIHAN = {
    "gemma": "Gemma 3 12B via Ollama",
    "qwen": "Gemma 3 4B via Ollama",
}


class Otak:
    def __init__(self, nama=None, tugas="naskah"):
        profile = os.environ.get("RIXSUN_PROFILE", "lite")
        default = "gemma" if profile == "standard" else "qwen"
        selected_model = os.environ.get("RIXSUN_OLLAMA_MODEL")
        if nama is None and selected_model in ("gemma3:4b", "gemma3:12b"):
            default = "gemma" if selected_model == "gemma3:12b" else "qwen"
        self.nama = nama or os.environ.get("RIXSUN_BRAIN", default)
        self.model = selected_model or ("gemma3:12b" if self.nama == "gemma" else "gemma3:4b")
        self.base_url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")

    def tanya(self, isi, max_tokens=1000, temp=0.0):
        if not getattr(self, "_ready", False):
            ensure_model(self.model, self.base_url)
            self._ready = True
        body = {
            "model": self.model,
            "prompt": isi,
            "stream": False,
            "format": "json",
            "options": {"temperature": temp, "num_predict": max_tokens, "num_ctx": max(8192, max_tokens + 4096)},
        }
        req = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=600) as response:
                result = json.load(response)
        except urllib.error.URLError as exc:
            raise RuntimeError("Ollama tidak merespons. Jalankan Ollama atau ulangi pemasangan.") from exc
        text = str(result.get("response", "")).strip()
        if not text:
            raise RuntimeError("Ollama mengembalikan jawaban kosong.")
        return text

    def unload(self):
        """Release Ollama's RAM/VRAM before loading the image model."""
        body = {"model": self.model, "prompt": "", "keep_alive": 0, "stream": False}
        req = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=60):
                pass
        except urllib.error.URLError:
            # Ollama may already have unloaded the model or shut down.
            pass


def ensure_model(model, url):
    """Only start/pull on the local Ollama endpoint managed by the installer."""
    import shutil
    import subprocess
    import time
    if model not in ("gemma3:4b", "gemma3:12b"):
        raise ValueError("Model Ollama tidak dikenal.")
    if url not in ("http://127.0.0.1:11434", "http://localhost:11434"):
        return
    def models():
        with urllib.request.urlopen(url + "/api/tags", timeout=4) as response:
            return [item["name"] for item in json.load(response)["models"]]
    try:
        available = models()
    except OSError:
        executable = shutil.which("ollama")
        if not executable:
            raise RuntimeError("Ollama tidak ditemukan. Jalankan kembali instalasi Windows.")
        print("Menjalankan Ollama…", flush=True)
        subprocess.Popen([executable, "serve"], env=dict(os.environ, OLLAMA_HOST="127.0.0.1:11434"),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(20):
            time.sleep(1)
            try:
                available = models()
                break
            except OSError:
                continue
        else:
            raise RuntimeError("Ollama belum siap. Periksa layanan Ollama lokal.")
    if model not in available:
        print(f"Mengunduh {model} melalui Ollama…", flush=True)
        request = urllib.request.Request(url + "/api/pull", data=json.dumps({"model": model, "stream": True}).encode(),
                                         headers={"Content-Type":"application/json"})
        last = ""
        with urllib.request.urlopen(request, timeout=600) as response:
            for line in response:
                step = json.loads(line)
                if "error" in step:
                    raise RuntimeError(step["error"])
                message = step.get("status", model)
                if step.get("total"):
                    message += f" {100 * step.get('completed',0) // step['total']}%"
                if message != last:
                    print(message, flush=True)
                    last = message
        if model not in models():
            raise RuntimeError(f"Unduhan {model} belum lengkap. Periksa koneksi dan ruang kosong.")
