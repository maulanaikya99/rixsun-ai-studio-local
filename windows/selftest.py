"""Offline export test. No AI model download or use of existing project outputs."""
import argparse
from pathlib import Path
import sys
import tempfile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from windows import pipeline as p


def test(folder, seconds=6, mode="film", voice=False, clips=True):
    p.check_tools()
    project = Path(folder) / "Uji Rixsun's · senja"
    images = project / "adegan"
    images.mkdir(parents=True, exist_ok=True)
    count = 4 if seconds == 30 else (8 if seconds >= 55 else 2)
    scenes = []
    for index in range(1, count+1):
        scenes.append(dict(tokoh=("Sari" if index%2 else "Bima") if mode == "film" else "",
                           gender="female" if index%2 else "male", label=f"Adegan {index}",
                           narasi=f"Adegan {index}. Matahari perlahan terbenam di balik pegunungan."))
        with p.Image.open(Path(__file__).parent / "ui" / "panorama.png") as image:
            image.crop((490, 0, 1052, 1000)).save(images / f"s{index:02d}.png")
    p.write(project / "naskah.json", dict(judul="Langit Senja", mode=mode, adegan=scenes))
    def tone(text, destination, gender):
        duration = max(0.5, (seconds - 1.8 - (count-1)*0.45) / count)
        hz = 480 if gender == "female" else 340
        p.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={hz}:duration={duration}", destination])
    p._make_audio(project, {}, seconds, None if voice else tone)
    if clips:
        directory = project / "klip"
        directory.mkdir(exist_ok=True)
        p.animate(None, images / "s01.png", directory / "s01.mp4", 3, {"profile":"lite"})
        p.write(directory / "status.json", {"s01": {"ok": True}})
    video = p.assemble(project, seconds)
    p.run(["ffmpeg", "-v", "error", "-xerror", "-i", video, "-f", "null", "-"])
    if "Adegan 1" not in video.with_suffix(".youtube.txt").read_text(encoding="utf-8"):
        raise RuntimeError("Metadata hilang.")
    print(f"PASS {video} | 1080x1920 30fps H.264 + AAC | {seconds}s | {count} adegan", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--voice", action="store_true")
    parser.add_argument("--seconds", type=int, default=6)
    parser.add_argument("--mode", default="film", choices=["film", "edukasi"])
    parser.add_argument("--keep")
    parser.add_argument("--zoom", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        test(args.keep or folder, args.seconds, args.mode, args.voice, not args.zoom)
