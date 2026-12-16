"""Exercise the actual film path using deterministic replacements for model inference."""
from pathlib import Path
import json
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path.cwd()))
from windows import pipeline as p

story = dict(judul="Senja: Hari Ini?", judul_youtube="Senja di Bukit", deskripsi_youtube="Sari dan Bima.",
             hashtag=["#senja","#alam"], tag=["senja","langit","alam","bukit","awan"], gaya="landscape",
             adegan=[dict(label="Senja",tokoh="Bima" if i%2 else "Sari",gender="male",
                         narasi="Mari kita mendaki bukit untuk menyaksikan matahari terbenam di balik pegunungan.",
                         gambar="Scenic sunset in Java",gerak="Clouds move slowly.") for i in range(4)])


def synthetic_audio(text, destination, settings, gender):
    freq = 440 if gender == "female" else 320
    p.run(["ffmpeg","-y","-v","error","-f","lavfi","-i",f"sine=frequency={freq}:duration=6.7",destination])


def images(tasks, settings):
    with p.Image.open("windows/ui/panorama.png") as source:
        for _, path in tasks:
            path.parent.mkdir(exist_ok=True)
            source.crop((490,0,1052,1000)).save(path)


def test(root):
    settings = dict(mode="film",seconds=30,visual_style="realistis",brain_model="gemma3:4b",
                    profile="lite",motion_mode="fast")
    with patch.object(p.brain.Otak,"tanya",return_value=json.dumps(story)), \
         patch.object(p.brain.Otak,"unload"), patch.object(p,"_windows_sapi",side_effect=synthetic_audio), \
         patch.object(p,"generate_images",side_effect=images) as generated:
        movie = p.run_pipeline("Senja", root, settings)
        assert p.complete(movie.parent) == movie
        assert p.run_pipeline("Senja",root,settings) == movie
        generated.assert_called_once()
    assert p.read(movie.parent / "naskah.json")["adegan"][0]["gender"] == "female"
    p.run(["ffmpeg","-v","error","-xerror","-i",movie,"-f","null","-"])
    print(f"PASS production, complete decode and resume | {movie}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        test(Path(sys.argv[1]) if len(sys.argv)>1 else Path(folder))
