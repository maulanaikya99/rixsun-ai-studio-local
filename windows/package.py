"""Build a ZIP from the runtime allowlist, without models, settings or user files."""
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = ["Install Windows.cmd"] + [
    "windows/" + file for file in (
        "README.md", "Rixsun.ico", "__init__.py", "app.py", "brain.py", "hardware.py", "pipeline.py",
        "selftest.py", "requirements.txt", "install.cmd", "install.ps1", "launch.cmd", "diagnose.cmd",
        "ui/index.html", "ui/studio.js", "ui/studio.css", "ui/panorama.png")
] + [
    "konten/" + file + ".py" for file in (
        "lafal", "musik", "naskah", "rakit", "series_runner", "reverse_runner", "youtube_engine")
]


def build(folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "RIXSUN-AI-Studio-Windows.zip"
    with ZipFile(path, "w") as archive:
        for name in FILES:
            data = (ROOT / name).read_bytes()
            if not name.endswith((".png", ".ico")):
                data = data.replace(b"\r\n", b"\n")
                if b"\x00" in data:
                    raise ValueError("Invalid encoding: " + name)
                if name.endswith(".py"):
                    compile(data, name, "exec")
                if name.endswith((".ps1", ".cmd")):
                    data = data.replace(b"\n", b"\r\n")
            entry = ZipInfo(name)
            entry.create_system = 0
            entry.external_attr = 0x20
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(path) as archive:
        if archive.testzip() or archive.namelist() != FILES:
            raise ValueError("ZIP validation failed.")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".zip.sha256").write_bytes(f"{digest}  {path.name}\n".encode("ascii"))
    print(f"{path} | {len(FILES)} files | SHA256 {digest}")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
