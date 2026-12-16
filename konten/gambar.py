#!/usr/bin/env python3
"""Tahap 3 - FLUX.1 schnell (lokal) menggambar tiap adegan dari prompt Gemma.
Usage: gambar.py <folder proyek> [nomor adegan...]   -> adegan/sNN.png (768x1360), tiap gambar dibuka di layar."""
import json, os, re, subprocess, sys, time

AI = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # folder AI (portabel)
MODEL = f"{AI}/models/flux-1-schnell-mflux-q4"
W, H, STEPS = 768, 1360, 4
P = sys.argv[1]
OUT = os.path.join(P, "adegan")
NASKAH = json.load(open(os.path.join(P, "naskah.json")))


# Gaya motion graphic tetap (bukan 3D/foto): Gemma memilih gaya sendiri dan sering menghasilkan foto realistis.
# GAYA_ASLI=1 = pakai gaya dari naskah.
GAYA_PRESET = {
    "2d": ("Flat 2D vector motion graphic illustration, bold simple geometric shapes, clean icons and infographic elements, "
           "smooth color gradient background in deep blue and teal with bright orange and yellow accents, minimal, "
           "no people, no photorealism, not a 3D render, no depth of field, sharp edges"),
    "3d": ("High-end 3D Pixar-style animated render, rich cinematic lighting, Octane render, Unreal Engine 5 aesthetic, "
           "vibrant detailed textures, natural depth of field, accurate scene-matched environment"),
    "realistis": ("Candid unretouched DSLR photograph, shot on 35mm lens f/1.8, natural ambient daylight, "
                  "authentic real-world textures, documentary photojournalism"),
}

ORANG_RE = re.compile(
    r"\b(?:person|people|human|man|woman|men|women|boy|girl|child|children|elder|farmer|barista|worker|vendor|"
    r"seller|student|merchant|trader|artisan|driver|crowd|family|couple|face|portrait|hands?|someone)\b",
    re.I,
)


def prompt(a):
    gv = os.environ.get("GAYA_VISUAL", "2d").lower()
    if os.environ.get("GAYA_ASLI") == "1":
        gaya = NASKAH['gaya']
    elif gv == "realistis":
        gaya = GAYA_PRESET["realistis"]
    elif gv in GAYA_PRESET:
        gaya = f"{GAYA_PRESET[gv]}. {NASKAH.get('gaya', '')}"
    else:
        gaya = GAYA_PRESET["2d"]
    if gv == "realistis":
        # Only add skin/face cues when the scene actually depicts a person so objects/maps do not sprout faces.
        if ORANG_RE.search(a["gambar"]):
            ekor = "Real Indonesian person, natural skin pores, authentic facial features, sharp 35mm focus, no text, no watermark."
        else:
            ekor = "Authentic physical textures, natural daylight, sharp 35mm focus, no text, no watermark."
    else:
        ekor = "No text, no letters, no logo, no watermark; any screen shows only clean UI icons or abstract visuals."
    is_film = NASKAH.get("mode") == "film" or os.environ.get("MODE_NASKAH", "").lower() == "film"
    if is_film:
        framing = "Cinematic wide-to-medium movie composition showing environment and full torso, no extreme close-up, no tight face crop."
        if ORANG_RE.search(a["gambar"]):
            safety = "Authentic period-accurate traditional cultural attire, natural posture, clean anatomy, consistent character age and face."
        else:
            safety = "Grand atmospheric historical architecture and environment, rich depth, no modern elements."
        return f"{gaya.rstrip('.')}. {framing} {a['gambar'].rstrip('.')}. {safety} Vertical 9:16 cinema frame. {ekor}"
    if ORANG_RE.search(a["gambar"]):
        safety = "Wholesome family-friendly scene, modest full casual clothing, natural upright posture, clean anatomy, safe for all ages."
    else:
        safety = "Wholesome family-friendly educational visual, clean natural shapes, no people, safe for all ages."
    return f"{gaya.rstrip('.')}. {a['gambar'].rstrip('.')}. {safety} Vertical 9:16 portrait. {ekor}"


def main():
    os.makedirs(OUT, exist_ok=True)
    pilih = [int(x) for x in sys.argv[2:]] or list(range(1, len(NASKAH["adegan"]) + 1))
    todo = [i for i in pilih if not os.path.exists(f"{OUT}/s{i:02d}.png")]
    if not todo:
        print("semua gambar sudah ada", flush=True); return
    from mflux.models.flux.variants.txt2img.flux import Flux1
    from mflux.models.common.config.model_config import ModelConfig
    t = time.time()
    flux = Flux1(model_path=MODEL, model_config=ModelConfig.schnell())
    print(f"FLUX dimuat dalam {time.time() - t:.0f} dtk", flush=True)
    for i in todo:
        a = NASKAH["adegan"][i - 1]
        out = f"{OUT}/s{i:02d}.png"
        print(f"\n[{i}/{len(NASKAH['adegan'])}] {a['label']}\n  prompt: {prompt(a)}", flush=True)
        t = time.time()
        img = flux.generate_image(seed=1000 + i, prompt=prompt(a), num_inference_steps=STEPS, height=H, width=W)
        img.save(path=out, overwrite=True)
        print(f"  selesai {time.time() - t:.0f} dtk -> {os.path.basename(out)}", flush=True)
        # silent background mode


if __name__ == "__main__":
    main()
