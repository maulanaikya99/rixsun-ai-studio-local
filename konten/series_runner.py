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
    "realistis": ("cinematic live-action Indonesian historical drama photography, dramatic warm torchlight and moonlight, 35mm lens, authentic Javanese royal palace setting", "cinematic live-action Indonesian historical drama"),
}

def tanya_gemma(model, prompt, max_tok=4000):
    if hasattr(model, "tanya"):
        return model.tanya(prompt, max_tokens=max_tok)
    from mlx_lm import generate
    return generate(model.model, model.tok, prompt=prompt, max_tokens=max_tok, verbose=False)

def ekstrak_json(raw):
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        raise ValueError("JSON tidak ditemukan pada respons AI")
    return json.loads(m.group(0))

def write_json(name, data):
    path = Path(name)
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def main(render=None, completed=None):
    proyek_root = os.path.abspath(sys.argv[1])
    gaya = sys.argv[2].lower() if len(sys.argv) > 2 else "realistis"
    mode_vid = sys.argv[3] if len(sys.argv) > 3 else "ai"
    sumber = " ".join(sys.argv[4:]).strip()
    os.makedirs(proyek_root, exist_ok=True)

    target_part = int(os.environ.get("TOTAL_PART", "30"))
    target_part = max(5, min(40, target_part))

    print(f"[1/5] Menyiapkan Master Blueprint Series Film ({target_part} Part @ 60 detik = {target_part} menit) ...", flush=True)

    # Baca sumber (bisa file .txt lokal, link YouTube, atau teks premis langsung)
    if os.path.exists(sumber):
        judul_asli = os.path.splitext(os.path.basename(sumber))[0].replace("_", " ").title()
        if sumber.lower().endswith(".txt"):
            teks_sumber = Path(sumber).read_text(encoding="utf-8-sig", errors="ignore").strip()
        else:
            judul_asli, _, teks_sumber = ambil_transkrip(sumber, os.path.join(proyek_root, "_ref"))
    elif sumber.startswith(("http://", "https://")):
        judul_asli, _, teks_sumber = ambil_transkrip(sumber, os.path.join(proyek_root, "_ref"))
    else:
        judul_asli = sumber[:60].strip()
        teks_sumber = sumber

    teks_bersih = re.sub(r"\s+", " ", teks_sumber or "").strip()
    if len(teks_bersih.split()) < 15:
        raise RuntimeError("Sumber cerita terlalu pendek. Masukkan file cerita atau premis yang jelas.")

    model = Otak()

    # Tahap A: Bangun Master Blueprint (Judul Seri, Character Bible, dan Sinopsis 30 Part)
    blueprint_path = os.path.join(proyek_root, "master_blueprint.json")
    if os.path.exists(blueprint_path):
        blueprint = json.loads(Path(blueprint_path).read_text(encoding="utf-8"))
        print("  Master blueprint sudah ada, melanjutkan dari cache ...", flush=True)
    else:
        bp_prompt = f"""You are a master showrunner and screenwriter for Indonesian vertical short drama series ({target_part} episodes, 1 minute per episode).
Based on the story concept below, design a gripping, cohesive {target_part}-PART SERIES OUTLINE with zero filler and escalating drama, betrayal, secret identity, and climax.

SOURCE CONCEPT:
{teks_bersih[:6500]}

STRICT RULES:
1. Define 4 to 5 consistent main characters with fixed Indonesian names, fixed gender ("male" or "female"), and identical English visual descriptions (age, Javanese ethnicity, hair, traditional attire) so every single part looks 100% consistent.
2. Outline ALL {target_part} parts sequentially from Part 1 to Part {target_part}. Every part must advance the plot with a clear dramatic event and end on a sharp cliffhanger (except the final part).
3. Keep each part summary concise (1-2 sentences in Bahasa Indonesia).

Reply with valid JSON only, no explanation:
{{
  "judul_seri": "Judul Seri Singkat",
  "karakter_bible": "English visual & gender description of all main characters to repeat verbatim in image prompts",
  "daftar_part": [
    {{"part": 1, "judul_part": "Judul Singkat", "ringkasan": "Ringkasan kejadian utama dan cliffhanger part ini dalam Bahasa Indonesia"}}
  ]
}}"""
        blueprint = None
        for coba in range(1, 5):
            raw_bp = tanya_gemma(model, bp_prompt, 4096).strip()
            try:
                cand = ekstrak_json(raw_bp)
                if [int(row["part"]) for row in cand.get("daftar_part", [])] == list(range(1, target_part + 1)):
                    blueprint = cand
                    break
            except Exception as e:
                print(f"  Blueprint percobaan {coba} gagal ({e}), mengulang ...", flush=True)
        if not blueprint:
            raise RuntimeError(f"Gagal menyusun {target_part} bagian lengkap.")
        write_json(blueprint_path, blueprint)

    judul_seri = blueprint.get("judul_seri") or judul_asli
    char_bible = blueprint.get("karakter_bible") or ""
    daftar_part = blueprint.get("daftar_part", [])
    total_ep = len(daftar_part)
    if render and [int(row["part"]) for row in daftar_part] != list(range(1, target_part + 1)):
        raise RuntimeError("Daftar episode belum lengkap.")

    # Sinkronkan parameter validasi FILM (100% dialog antar-karakter, 60 detik = 8 adegan)
    durasi_target = 60
    jumlah_adegan = 8
    nk.MODE_NASKAH = "film"
    nk.DURASI_TARGET = durasi_target
    nk.N = jumlah_adegan
    nk.KATA_MIN = int(durasi_target * 1.55)
    nk.KATA_MAX = int(durasi_target * 2.30)
    nk.KATA_ADEGAN_MIN = max(7, nk.KATA_MIN // jumlah_adegan)
    nk.KATA_ADEGAN_MAX = max(nk.KATA_ADEGAN_MIN + 4, nk.KATA_MAX // jumlah_adegan)
    os.environ["GAYA_VISUAL"] = gaya
    gaya_instruksi, gaya_singkat = GAYA_MAP.get(gaya, GAYA_MAP["realistis"])

    studio_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    konten_sh = os.path.join(studio_dir, "konten", "konten.sh")
    ringkasan_sebelumnya = "Ini adalah Part 1 (pembuka seri)."

    for item in daftar_part:
        idx = int(item.get("part", 1))
        judul_part = item.get("judul_part", f"Bagian {idx}")
        ringkasan_part = item.get("ringkasan", "")
        ep_dir = os.path.join(proyek_root, f"Part_{idx:02d}")
        os.makedirs(ep_dir, exist_ok=True)

        # Lewati jika MP4 part ini sudah selesai dirender sebelumnya (aman untuk resume)
        sudah_mp4 = [f for f in os.listdir(ep_dir) if f.endswith(".mp4")]
        if sudah_mp4 and (not completed or completed(ep_dir)):
            print(f"SERIES_PART={idx:02d}/{total_ep}|{judul_part} (Selesai)", flush=True)
            print(f"\n>>> PART {idx:02d}/{total_ep} sudah selesai ({sudah_mp4[0]}), dilewati <<<", flush=True)
            if os.path.exists(os.path.join(ep_dir, "naskah.json")):
                prev_n = json.loads(Path(os.path.join(ep_dir, "naskah.json")).read_text(encoding="utf-8"))
                ringkasan_sebelumnya = f"Part {idx}: {ringkasan_part} | Dialog terakhir: {prev_n['adegan'][-1]['narasi']}"
            continue

        print(f"SERIES_PART={idx:02d}/{total_ep}|{judul_part}", flush=True)
        print(f"\n>>> MENYUSUN & MEMPRODUKSI PART {idx:02d}/{total_ep} (60 detik | 100% Dialog) <<<", flush=True)
        naskah_path = os.path.join(ep_dir, "naskah.json")

        if not os.path.exists(naskah_path):
            ending_rule = (
                "Deliver the final emotional climax and resolution of the entire series."
                if idx == total_ep else
                "End scene 8 with a sharp, dramatic cliffhanger line that forces viewers to watch the next part."
            )
            ep_prompt = f"""You are an acclaimed Indonesian vertical drama screenwriter (TikTok & YouTube Shorts, 9:16).
Write PART {idx} OF {total_ep} for the series "{judul_seri}" (Episode title: "{judul_part}").
Target duration: {durasi_target} seconds ({jumlah_adegan} scenes).

CHARACTER & VISUAL BIBLE (STRICT CONTINUITY):
{char_bible}

PREVIOUS PART RECAP:
{ringkasan_sebelumnya}

PLOT OUTLINE FOR PART {idx}:
{ringkasan_part}

CRITICAL FILM & STORYTELLING RULES:
1. SCENE 1 MUST BE NARRATOR OPENING ("tokoh": "Narator", "gender": "male"): The narrator tells the audience in engaging Indonesian storytelling what is happening in this episode, introducing the royal palace setting, the characters' situation, and the stakes so the story is 100% clear before characters speak.
2. SCENES 2 TO {jumlah_adegan} MUST BE CHARACTER DIALOGUE: Direct back-and-forth spoken dialogue between the characters from the Character Bible that naturally flows from Scene 1's narration, building tension and emotional drama.
3. {ending_rule}
4. "tokoh": "Narator" for Scene 1, and exact character name from Character Bible for Scenes 2..{jumlah_adegan}.
5. "gender": strictly "male" for Narator, and strictly "male" or "female" matching the speaking character's true gender.
6. "narasi": For Scene 1, clear storytelling narration in Bahasa Indonesia; for Scenes 2..{jumlah_adegan}, natural spoken Indonesian dialogue (do NOT put speaker's name inside the text), 8-{nk.KATA_ADEGAN_MAX + 22} words per scene, total {int(nk.KATA_MIN * 0.85)}-{int(nk.KATA_MAX * 1.60)} words.
7. "label": 1-2 word Indonesian beat (e.g. "Prolog Istana", "Fitnah Dapur").
8. "gambar": English cinematic movie prompt matching ({gaya_instruksi}), 35-65 words:
   - Scene 1: Wide establishing shot of the ancient Javanese palace/royal kitchen and characters in full view.
   - Scenes 2..{jumlah_adegan}: Varied film angles (medium full shot knees-up, over-the-shoulder two-shot showing both characters, or medium waist-up shot — NEVER extreme face-only close-up), repeating exact character age, face, and traditional Javanese royal/servant attire from Character Bible. No modern clothes, no text, no logos.
9. "gerak": English image-to-video motion prompt, 15-35 words, present tense, describing natural body language, lip movement when talking, flickering torchlight, and smooth cinematic camera pan/dolly.
10. "gaya": one English sentence describing the consistent visual style ({gaya_singkat}).
11. "judul": concise Indonesian title with "Part {idx}", max 4 words.
12. "judul_youtube": compelling Indonesian title including "Part {idx}/{total_ep}", max 70 characters.
13. "deskripsi_youtube": 2-3 atmospheric Indonesian sentences teasing Part {idx} without spoiling the twist.
14. "hashtag": 2-3 relevant Indonesian hashtags starting with # (e.g. #DramaJawa, #FilmPendek).
15. "tag": 5-8 relevant Indonesian search tags.

Reply with valid JSON only, no explanation:
{{"judul": "...", "judul_youtube": "...", "deskripsi_youtube": "...", "hashtag": ["#..."], "tag": ["..."],
"gaya": "...", "adegan": [{{"label": "...", "tokoh": "...", "gender": "male", "narasi": "...", "gambar": "...", "gerak": "..."}}]}}"""

            data_ep = None
            cur_p = ep_prompt
            for coba in range(1, 5):
                raw = tanya_gemma(model, cur_p, 4000).strip()
                try:
                    data_ep = nk.periksa(raw)
                    break
                except Exception as e:
                    print(f"  Part {idx:02d} percobaan {coba}: validasi ({e}), memperbaiki ...", flush=True)
                    cur_p = f"{ep_prompt}\n\nYour previous JSON failed validation: {e}. Fix ONLY that issue. JSON only.\nPrevious JSON:\n{raw[:9000]}"

            if not data_ep:
                if render:
                    raise RuntimeError(f"Naskah episode {idx} belum valid. Jalankan kembali untuk melanjutkan.")
                print(f"!! Part {idx:02d} gagal menyusun naskah valid setelah 4 percobaan, melewati...", flush=True)
                continue

            data_ep["mode"] = "film"
            data_ep["topik"] = f"{judul_seri} Part {idx}"
            write_json(naskah_path, data_ep)
        else:
            data_ep = json.loads(Path(naskah_path).read_text(encoding="utf-8"))

        ringkasan_sebelumnya = f"Part {idx} ({judul_part}): {ringkasan_part} | Dialog terakhir: {data_ep['adegan'][-1]['narasi']}"

        env = os.environ.copy()
        env["MODE_NASKAH"] = "film"
        env["DURASI_TARGET"] = str(durasi_target)
        env["ADEGAN"] = str(jumlah_adegan)
        env["GAYA_VISUAL"] = gaya
        env["PROYEK"] = ep_dir
        if render:
            model.unload()
            render(ep_dir, durasi_target)
            continue
        r = subprocess.run(["bash", konten_sh, mode_vid, f"{judul_seri} Part {idx}"], env=env)
        if r.returncode != 0:
            print(f"!! Part {idx:02d} mengalami kendala render, lanjut ke part berikutnya...", flush=True)

    del model

if __name__ == "__main__":
    main()
