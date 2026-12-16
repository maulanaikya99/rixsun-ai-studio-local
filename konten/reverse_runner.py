#!/usr/bin/env python3
import json, math, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pathlib import Path
from otak import Otak
from youtube_engine import ambil_transkrip
import naskah as nk

GAYA_MAP = {
    "2d": ("clean 2D flat editorial illustration, bold shapes, rich shading", "2D flat editorial illustration"),
    "3d": ("detailed 3D cinematic render, realistic textures, volumetric lighting, depth of field", "3D cinematic render"),
    "realistis": ("authentic documentary photography, real-world natural lighting, 35mm lens, sharp focus, true historical/cultural accuracy", "authentic documentary photography"),
}

def tanya_gemma(model, prompt, max_tok=4000):
    if hasattr(model, "tanya"):
        return model.tanya(prompt, max_tokens=max_tok)
    from mlx_lm import generate
    return generate(model.model, model.tok, prompt=prompt, max_tokens=max_tok, verbose=False)

def main(render=None):
    proyek_dir = os.path.abspath(sys.argv[1])
    gaya = sys.argv[2].lower() if len(sys.argv) > 2 else "realistis"
    mode_vid = sys.argv[3] if len(sys.argv) > 3 else "ai"
    sumber = " ".join(sys.argv[4:]).strip()
    os.makedirs(proyek_dir, exist_ok=True)

    print("[1/5] Membedah transkrip & alur asli video referensi ...", flush=True)
    judul_asli, durasi_asli, transkrip = ambil_transkrip(sumber, os.path.join(proyek_dir, "_ref"))
    transkrip_bersih = re.sub(r"\s+", " ", transkrip or "").strip()

    if len(transkrip_bersih.split()) < 15:
        raise RuntimeError(
            f"Transkrip video referensi terlalu pendek ({len(transkrip_bersih.split())} kata). "
            "Video tanpa narasi/subtitle tidak diproses agar AI tidak berhalusinasi mengarang cerita."
        )

    durasi_target = max(30, min(600, int(durasi_asli)))
    jumlah_adegan = max(4, round(durasi_target / 7.0))
    kata_min = int(durasi_target * 1.55)
    kata_max = int(durasi_target * 2.25)
    adg_min = max(6, kata_min // jumlah_adegan)
    adg_max = max(adg_min + 4, (kata_max // jumlah_adegan) + 12)

    gaya_instruksi, gaya_singkat = GAYA_MAP.get(gaya, GAYA_MAP["realistis"])
    print(f"Referensi: '{judul_asli}' ({durasi_asli} dtk, {len(transkrip_bersih.split())} kata) -> {jumlah_adegan} adegan", flush=True)

    # Sinkronkan parameter global naskah.py untuk validasi periksa()
    nk.MODE_NASKAH = "edukasi"
    nk.DURASI_TARGET = durasi_target
    nk.N = jumlah_adegan
    nk.KATA_MIN = kata_min
    nk.KATA_MAX = kata_max
    nk.KATA_ADEGAN_MIN = adg_min
    nk.KATA_ADEGAN_MAX = adg_max
    os.environ["GAYA_VISUAL"] = gaya

    model = Otak()
    prompt = f"""You are a strict, faithful Indonesian script adapter and documentary editor.
Your job is to adapt the REFERENCE VIDEO TRANSCRIPT below into a {jumlah_adegan}-scene vertical video script in Bahasa Indonesia WITHOUT inventing facts, characters, or unrelated plots.

REFERENCE TITLE: {judul_asli}
TARGET DURATION: {durasi_target} seconds ({jumlah_adegan} scenes)
REFERENCE TRANSCRIPT (SOURCE OF TRUTH):
{transkrip_bersih[:7500]}

STRICT ANTI-HALLUCINATION RULES (100% FIDELITY TO REFERENCE):
1. FOLLOW THE EXACT CHRONOLOGICAL ORDER AND FACTS OF THE REFERENCE TRANSCRIPT from beginning to end across {jumlah_adegan} scenes.
2. NEVER invent fictional characters, fake dialogues, dramatic soap-opera plots, or outside trivia that do NOT exist in the REFERENCE TRANSCRIPT.
3. If the reference transcript is in English or another language, translate and adapt its exact meaning into natural, fluent, authoritative Bahasa Indonesia.
4. Every specific name, number, year, place, cause, and conclusion in your narration MUST come directly from the REFERENCE TRANSCRIPT.
5. "narasi": fluent Bahasa Indonesia voiceover narration, 1-2 clear sentences per scene, {adg_min}-{adg_max} words per scene (total {kata_min}-{kata_max} words across all {jumlah_adegan} scenes). Use digits for numbers and years.
6. "label": short 1-3 word Indonesian topic keyword (never script labels like Hook/Intro/Penutup).
7. "gambar": detailed English visual prompt matching style ({gaya_instruksi}), 30-65 words. Must depict the EXACT subject, era, location, and action described in that scene's narration. Strict historical/cultural accuracy: zero modern clothes/gadgets in historical scenes; no text, letters, logos, or watermarks.
8. "gerak": English image-to-video motion prompt, 15-35 words, present tense, describing subtle natural subject motion and camera movement.
9. "gaya": one English sentence describing the consistent visual style ({gaya_singkat}) for all scenes.
10. "judul": concise Indonesian title, max 4 words.
11. "judul_youtube": engaging, accurate Indonesian YouTube title, max 70 characters, no all-caps spam.
12. "deskripsi_youtube": 2-3 concise Indonesian sentences summarizing the video accurately.
13. "hashtag": array of 2-3 relevant Indonesian hashtags starting with #.
14. "tag": array of 5-8 relevant Indonesian search tags.

Reply with valid JSON only, no markdown fences or explanation:
{{"judul": "...", "judul_youtube": "...", "deskripsi_youtube": "...", "hashtag": ["#..."], "tag": ["..."],
"gaya": "...", "adegan": [{{"label": "...", "narasi": "...", "gambar": "...", "gerak": "..."}}]}}"""

    data_naskah = None
    cur_prompt = prompt
    for coba in range(1, 5):
        raw = tanya_gemma(model, cur_prompt, max(4000, jumlah_adegan * 220)).strip()
        Path(proyek_dir, f"reverse_raw_{coba}.txt").write_text(raw, encoding="utf-8")
        try:
            data_naskah = nk.periksa(raw)
            break
        except Exception as e:
            print(f"  percobaan {coba}: validasi naskah ({e}), memperbaiki ...", flush=True)
            cur_prompt = (
                f"{prompt}\n\nYour previous JSON failed validation: {e}. "
                f"Fix ONLY that issue while staying 100% faithful to the REFERENCE TRANSCRIPT. Return JSON only.\n"
                f"Previous JSON:\n{raw[:9000]}"
            )

    if render:
        model.unload()
    del model
    if not data_naskah:
        raise RuntimeError("Gagal menyusun naskah reverse yang valid setelah 4 percobaan.")

    data_naskah["mode"] = "edukasi"
    data_naskah["topik"] = judul_asli
    data_naskah["sumber"] = [{"judul": judul_asli, "url": sumber}]
    Path(proyek_dir, "naskah.json").write_text(
        json.dumps(data_naskah, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    Path(proyek_dir, "referensi.txt").write_text(
        f"JUDUL: {judul_asli}\nSUMBER: {sumber}\n\nTRANSKRIP ASLI:\n{transkrip_bersih}\n", encoding="utf-8"
    )
    print(f"Naskah reverse tervalidasi ({len(data_naskah['adegan'])} adegan) -> lanjut produksi!", flush=True)

    studio_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    konten_sh = os.path.join(studio_dir, "konten", "konten.sh")

    env = os.environ.copy()
    env["MODE_NASKAH"] = "edukasi"
    env["DURASI_TARGET"] = str(durasi_target)
    env["ADEGAN"] = str(jumlah_adegan)
    env["GAYA_VISUAL"] = gaya
    env["PROYEK"] = proyek_dir
    if render:
        return render(proyek_dir, durasi_target)
    subprocess.run(["bash", konten_sh, mode_vid, judul_asli], env=env, check=True)

if __name__ == "__main__":
    main()
