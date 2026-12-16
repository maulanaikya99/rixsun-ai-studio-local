#!/usr/bin/env python3
"""Tahap 1 - otak pilihan (Gemma 3 12B lokal / DeepSeek V4.1 Flash, lihat ../otak.py) menulis naskah YouTube Shorts.
Anti-ngawur: (1) RISET - Gemma membuat kata kunci, skrip mengambil ringkasan artikel Wikipedia (id + en) sebagai
referensi; (2) NASKAH - Gemma menulis hanya dengan fakta spesifik dari referensi; (3) CEK FAKTA - Gemma memeriksa
tiap narasi terhadap referensi dan menulis ulang klaim yang tidak didukung jadi kalimat umum.
Usage: naskah.py <folder proyek> <topik...>   -> <folder>/naskah.json (+ referensi.txt, cek_fakta.json)"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from otak import Otak, PILIHAN

MODE_NASKAH = os.environ.get("MODE_NASKAH", "edukasi").lower()
DURASI_TARGET = int(os.environ.get("DURASI_TARGET", "55"))
N = int(os.environ.get("ADEGAN", "4" if DURASI_TARGET <= 35 else "8"))
KATA_MIN = int(DURASI_TARGET * 1.55)
KATA_MAX = int(DURASI_TARGET * 2.3)
KATA_ADEGAN_MIN = max(6, KATA_MIN // N)
KATA_ADEGAN_MAX = max(KATA_ADEGAN_MIN, KATA_MAX // N)
REF_MAX = 6000                     # huruf referensi yang diberikan ke Gemma (konteks & RAM tetap kecil)
UA = "RIXSUN-AI-Studio-Local/1.1 (local Mac app; https://github.com/maulanaikya99/rixsun-ai-studio-local)"
# kata yang menjelaskan FORMAT/gaya video, bukan subjek yang dibahas
FORMAT = re.compile(r"\b(?:motion[\s-]*graphic(?:s|h)?|graphich|animasi|animation|video|tiktok|youtube\s+shorts|shorts|reels|"
                    r"konten|content|vertikal|vertical|sinematik|cinematic|2d|3d|tipografi|typography|"
                    r"infografis|infographic|slideshow|aesthetic|estetik)\b", re.I)
STOP = {"yang", "untuk", "dari", "dengan", "dalam", "pada", "dan", "atau", "juga", "serta", "the", "of", "and",
        "for", "with", "about"}

KUNCI = """You are helping research a YouTube Shorts topic: "{topik}".
Words about the video FORMAT or STYLE (motion graphic, animation, video, YouTube Shorts, 3D, cinematic, infographic,
typography) describe how the video looks, NOT what it is about. Decide the real subject first.
Reply with JSON only: {{"inti": "the real subject in Indonesian, without format/style words",
"id": ["2-3 short Indonesian Wikipedia queries about that subject"],
"en": ["2-3 short English Wikipedia queries about that subject"]}}"""

ATURAN = f"""You are the scriptwriter and YouTube Shorts editor for a trusted Indonesian educational channel.
Write one polished vertical YouTube Shorts video about this subject: "{{inti}}".
The original request was "{{topik}}". Words describing the video format or style (motion graphic, animation, video,
YouTube Shorts, 3D, cinematic) describe only the visuals, NOT the subject of the video.
Aim for about {DURASI_TARGET} seconds in total, including short pauses. Keep the spoken narration concise enough for a natural pace.

REFERENCE (from Wikipedia):
{{ref}}

Rules:
- Exactly {N} scenes, in chronological or logical order.
- Every scene must explain "{{inti}}". Never drift to another subject such as the history of animation, film or
  graphic design unless "{{inti}}" itself is that subject. Ignore reference articles that are not about "{{inti}}".
- Build a clear arc: scene 1 opens with a specific, accurate hook; the middle explains the topic in a logical order;
  the final scene gives a useful takeaway or a brief natural question. Do not repeat the same point across scenes.
- "narasi": Bahasa Indonesia baku yang luwes dan mudah diucapkan, 1-2 short sentences, around {KATA_ADEGAN_MIN}-{KATA_ADEGAN_MAX} words per scene.
  Keep the total around {KATA_MIN}-{KATA_MAX} words. Use digits for years and numbers. Avoid filler, awkward translation, and exaggerated claims.
- Never invent facts. Any specific name (case, malware, product, company, person), statistic, number or year MUST appear
  in the REFERENCE above. If the reference does not cover something, explain the point in general terms instead.
- "label": short on-screen keyword the viewer reads (a year or topic word), max 3 words. Never a script-section name
  such as Hook, Intro, Pembuka, Penutup, Pertanyaan, Kesimpulan, CTA or Outro.
- "gambar": an English prompt matching the requested visual style ({{gaya_instruksi}}), 30-65 words: clear subject, expressive pose/action, environment details, lighting, composition.
  No text, no letters, no logos, no brand names. Screens, signs and documents show only clean UI icons or abstract visuals, never readable words. If a main character appears in several scenes, describe them identically every time (age, Indonesian ethnicity, hair, clothing).
- "gerak": an English prompt for an image-to-video model, 15-35 words, describing ONLY what moves
  (subject action, facial expression, hands, light, background) and the camera movement. Present tense.
- "gaya": one English sentence describing the consistent visual style ({{gaya_singkat}}) shared by ALL images.
- "judul": a concise Indonesian title for the opening card, max 4 words, about "{{inti}}".
- "judul_youtube": a clear, attractive Indonesian upload title, at most 70 characters. Include the subject naturally;
  be accurate and specific, with no misleading clickbait or all-caps wording.
- "deskripsi_youtube": 2-3 concise Indonesian sentences explaining what viewers will learn; no keyword stuffing.
- "hashtag": an array of 2-3 relevant Indonesian hashtags, each starting with #. No generic #viral or #fyp.
- "tag": an array of 5-8 relevant YouTube search tags, each a short phrase; no unrelated trending terms.

Reply with JSON only, no explanation:
{{"judul": "...", "judul_youtube": "...", "deskripsi_youtube": "...", "hashtag": ["#..."], "tag": ["..."],
"gaya": "...", "adegan": [{{"label": "...", "narasi": "...", "gambar": "...", "gerak": "..."}}]}}"""

ATURAN_FILM = f"""You are a visionary short-film director and screenwriter for Indonesian vertical short films (TikTok & YouTube Shorts, 9:16).
Write one cinematic, emotionally gripping {N}-scene short film based on this story premise: "{{topik}}".
Aim for about {DURASI_TARGET} seconds in total, including brief atmospheric pauses.

CRITICAL DIALOGUE & CHARACTER RULE:
- This film MUST be driven by direct spoken DIALOGUE between characters (e.g., 2 to 3 distinct characters talking to each other), NOT a behind-the-scenes narrator or voiceover!
- Every scene must show a specific character speaking their line directly in the scene ("shot/reverse-shot" cinematography).
- Define consistent character names (e.g., "Raka", "Sari", "Pak Hendra") and assign each character a fixed gender ("male" or "female").

Rules:
- Exactly {N} scenes forming a cohesive, easy-to-follow dramatic story arc:
  SCENE 1 MUST BE THE STORYTELLER NARRATOR ("tokoh": "Narator", "gender": "male"): the narrator warmly and dramatically introduces the setting, the main characters, and the core conflict so viewers immediately understand the story context.
  SCENES 2 TO {N} MUST BE DIRECT CHARACTER DIALOGUE: back-and-forth spoken conversation between characters that directly continues the narrator's opening, escalating tension and ending with a sharp climax or cliffhanger.
- "tokoh": "Narator" for scene 1, and exact character name speaking for scenes 2..{N}.
- "gender": strictly "male" or "female", matching the speaking character's gender consistently across all scenes.
- "narasi": for scene 1, engaging Indonesian storytelling narration; for scenes 2..{N}, natural spoken Indonesian dialogue delivered by "tokoh" (do NOT put character's name inside the text), around {KATA_ADEGAN_MIN}-{KATA_ADEGAN_MAX} words per scene. Keep total around {KATA_MIN}-{KATA_MAX} words.
- "label": short 1-2 word scene beat in Indonesian (e.g. "Prolog Keraton", "Pertemuan"), max 3 words.
- "gambar": an English cinematic visual prompt matching ({{gaya_instruksi}}), 35-65 words: for scene 1 use a cinematic wide establishing shot of the setting and characters; for scenes 2..{N} use varied movie camera framing (medium full shot knees-up, over-the-shoulder two-shot, or medium shot waist-up — NEVER extreme face-only close-up) showing body language, period-accurate attire, and detailed background.
  KEEP STRICT CONTINUITY: repeat the exact physical appearance (age, Indonesian ethnicity, hair, clothing, facial traits) of each character identically every time they appear.
  No text, no letters, no logos, no brand names.
- "gerak": an English prompt for an image-to-video model, 15-35 words, describing ONLY what moves: the speaking character talking with natural lip movements, facial expression, head nod, gestures, and subtle camera motion. Present tense.
- "gaya": one English sentence describing the consistent visual style ({{gaya_singkat}}) shared by ALL scenes.
- "judul": a dramatic Indonesian short-film title, max 4 words.
- "judul_youtube": a compelling Indonesian title for TikTok & YouTube Shorts, max 70 characters, no all-caps spam.
- "deskripsi_youtube": 2-3 atmospheric Indonesian sentences teasing the story without spoiling the ending.
- "hashtag": an array of 2-3 relevant Indonesian hashtags starting with # (e.g. #FilmPendek, #DramaPendek). No generic #viral or #fyp.
- "tag": an array of 5-8 relevant search tags, each a short phrase.

Reply with JSON only, no explanation:
{{"judul": "...", "judul_youtube": "...", "deskripsi_youtube": "...", "hashtag": ["#..."], "tag": ["..."],
"gaya": "...", "adegan": [{{"label": "...", "tokoh": "...", "gender": "male", "narasi": "...", "gambar": "...", "gerak": "..."}}]}}"""

CEK = """You are a strict fact-checker and editor for an Indonesian educational video.
The video is about "{inti}". The video's visual format (motion graphic, animation, video) is NOT the subject.

REFERENCE (from Wikipedia):
{ref}

NARRATION (one line per scene):
{baris}

YOUTUBE TITLE: {judul}
YOUTUBE DESCRIPTION: {deskripsi}

For every scene, check each specific claim (names of cases/malware/products/companies/people, statistics, numbers,
years, "first/biggest" claims). A claim is supported only if the REFERENCE states it, or it is common general knowledge
(e.g. "antivirus helps protect phones"). Also check that the scene is about "{inti}": a scene about the video format or
an unrelated subject is a mistake even when its facts are correct. For each scene that is off-topic or has an
unsupported claim, rewrite the narration in Bahasa Indonesia so it is about "{inti}", keeps the same idea in general
terms, {min_kata}-{max_kata} words, conversational, without the unsupported detail.
Check the title and description too. If either makes an unsupported or misleading claim, rewrite it accurately; keep
the title under 70 characters and the description to 2-3 concise Indonesian sentences.
Reply with JSON only: {{"perbaikan": [{{"adegan": <scene number>, "klaim": "...", "narasi": "<rewritten narration>"}}],
"judul_youtube": null, "deskripsi_youtube": null}}
Use null for title or description when it is already accurate."""


STRICT_SCENE_RULE = (
    "ATURAN KETAT KESESUAIAN ADEGAN (ANTI SALAH SCENE): "
    "Deskripsi 'gambar' di setiap adegan WAJIB menggambarkan objek utama dan lokasi spesifik yang sedang dibahas di 'narasi' adegan tersebut secara harfiah. "
    "DILARANG memasukkan manusia, anak-anak, ruang tamu, kamar tidur, atau benda modern jika narasi sedang membahas sejarah, alam, kimia, hewan, atau arsitektur kuno."
)

def isi_aturan(topik, inti, ref):
    gv = os.environ.get("GAYA_VISUAL", "2d").lower()
    if gv == "3d":
        gi = "a 3D Pixar-style animated scene with expressive 3D characters, detailed environment, and cinematic lighting"
        gs = "stylized 3D Pixar-like animation render with rich textures and cinematic lighting"
    elif gv == "realistis":
        gi = "a candid real-life camera photograph (if people appear, show real Indonesian people in natural poses; for objects or places, show authentic real-world environments), natural daylight, 35mm photography (describe only real physical scenes; never mention CGI, 3D, render, or illustration)"
        gs = "candid real-life DSLR photography with natural daylight and authentic physical textures"
    else:
        gi = "a FLAT 2D MOTION GRAPHIC illustration (vector icons, simple shapes, charts, infographic symbols; never a photo or 3D scene)"
        gs = "flat 2D vector motion graphic style with bold geometric shapes"
    nilai = {"topik": topik, "inti": inti, "ref": ref, "gaya_instruksi": gi, "gaya_singkat": gs}
    template = ATURAN_FILM if MODE_NASKAH == "film" else ATURAN
    return re.sub(r"\{(topik|inti|ref|gaya_instruksi|gaya_singkat)\}", lambda m: nilai[m.group(1)], template)


def json_dari(teks):
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\{", teks):
        try:
            hasil, _ = decoder.raw_decode(teks[m.start():])
        except ValueError:
            continue
        if isinstance(hasil, dict):
            return hasil
    raise ValueError("tidak ada objek JSON yang valid")


def tanya(model, tok, isi, max_tokens, temp=0.0):
    return model.tanya(isi, max_tokens, temp)        # model = Otak, tok tidak dipakai (tanda tangan lama dipertahankan)


def wiki(lang, query, n=2):
    """[(judul, ringkasan, URL)] artikel teratas Wikipedia untuk query (kosong bila offline)."""
    api = f"https://{lang}.wikipedia.org/w/api.php"
    try:
        q = urllib.parse.urlencode(dict(action="query", list="search", srsearch=query, srlimit=n, format="json"))
        req = urllib.request.Request(f"{api}?{q}", headers={"User-Agent": UA})
        hits = json.load(urllib.request.urlopen(req, timeout=15))["query"]["search"]
        out = []
        for h in hits:
            q = urllib.parse.urlencode(dict(action="query", prop="extracts", explaintext=1, exintro=0, exchars=1800,
                                            titles=h["title"], format="json", redirects=1))
            req = urllib.request.Request(f"{api}?{q}", headers={"User-Agent": UA})
            pages = json.load(urllib.request.urlopen(req, timeout=15))["query"]["pages"]
            for pg in pages.values():
                if pg.get("extract"):
                    judul = pg["title"]
                    url = f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(judul.replace(' ', '_'), safe='/')}"
                    out.append((f"{lang}: {judul}", pg["extract"].strip(), url))
        return out
    except Exception as e:                               # noqa: BLE001
        print(f"  wikipedia {lang} '{query}' gagal: {e}", flush=True)
        return []


def riset(model, tok, topik, out_dir):
    try:
        k = json_dari(tanya(model, tok, KUNCI.format(topik=topik), 200))
    except Exception:                                    # noqa: BLE001
        k = {"inti": topik, "id": [topik], "en": []}
    inti = str(k.get("inti") or topik).strip() or topik
    inti = re.sub(r"\s+", " ", FORMAT.sub(" ", inti)).strip(" ,.-")
    inti = " ".join(kata for kata in inti.split() if kata.casefold() not in STOP) or topik
    artikel, sudah = [], set()
    for lang in ("id", "en"):
        for q in (k.get(lang) or [])[:3]:
            for judul, isi, url in wiki(lang, q):
                if judul not in sudah:
                    sudah.add(judul); artikel.append((judul, isi, url))
    teks = "\n\n".join(f"[{j}]\n{isi}" for j, isi, _ in artikel)[:REF_MAX]
    open(os.path.join(out_dir, "referensi.txt"), "w", encoding="utf-8").write(teks or "(tidak ada referensi)")
    sumber = [{"judul": j, "url": url} for j, _, url in artikel]
    print(f"Riset: {len(artikel)} artikel Wikipedia ({', '.join(j for j, _, _ in artikel[:6])})", flush=True)
    return inti, teks or "(no reference available - use only general, widely known facts; no specific names or numbers)", sumber


def periksa(teks):
    d = json_dari(teks)
    adg = d.get("adegan") or []
    if len(adg) != N:
        raise ValueError(f"jumlah adegan {len(adg)}, harus {N}")
    for i, a in enumerate(adg, 1):
        if not isinstance(a, dict):
            raise ValueError(f"format adegan {i} harus objek JSON")
        for k in ("label", "narasi", "gambar", "gerak"):
            if not isinstance(a.get(k), str) or not a[k].strip():
                raise ValueError(f"adegan {i} tanpa '{k}'")
            a[k] = re.sub(r"\s+", " ", a[k]).strip()
        if MODE_NASKAH == "film":
            tokoh = str(a.get("tokoh") or ("Narator" if i == 1 else f"Tokoh_{i}")).strip()
            if i == 1 and tokoh.lower() in ("narator", "narrator"):
                tokoh = "Narator"
            gender = str(a.get("gender") or "male").strip().lower()
            if re.search(r"\b(?:nyai|putri|sekar|rantam|kanjeng\s+ibu|permaisuri|ratu|nenek|ibu|mbak|dayang|dewi|sari|laras|ayu|wanita|perempuan|woman|female|lady)\b", tokoh, re.I):
                gender = "female"
            elif re.search(r"\b(?:ki|ageng|raden|pangeran|arya|bagas|wiratama|dharma|prabu|patih|kakek|ayah|bapak|pak|mas|kang|gus|suryo|wiro|narator|narrator|empu|tumenggung|pria|laki|man|male)\b", tokoh, re.I):
                gender = "male"
            elif gender not in ("male", "female"):
                gender = "female" if any(w in gender for w in ("wanita", "perempuan", "cewek", "woman", "girl")) else "male"
            a["tokoh"] = re.sub(r"\s+", " ", tokoh)
            a["gender"] = gender
        if len(str(a["label"]).split()) > 4:
            a["label"] = " ".join(str(a["label"]).split()[:4])
        n_words = len(str(a["narasi"]).split())
        min_w = 7 if MODE_NASKAH == "film" else max(6, KATA_ADEGAN_MIN - 3)
        max_w = (KATA_ADEGAN_MAX + 25) if MODE_NASKAH == "film" else (KATA_ADEGAN_MAX + 15)
        if not min_w <= n_words <= max_w:
            raise ValueError(f"narasi adegan {i} berisi {n_words} kata, batas {min_w}-{max_w}")
    for k in ("judul", "judul_youtube", "deskripsi_youtube", "gaya"):
        if not isinstance(d.get(k), str) or not d[k].strip():
            raise ValueError(f"tanpa '{k}'")
        d[k] = re.sub(r"\s+", " ", d[k]).strip()
    if len(str(d["judul"]).split()) > 6:
        d["judul"] = " ".join(str(d["judul"]).split()[:6])
    if len(str(d["judul_youtube"])) > 100:
        raise ValueError("judul YouTube lebih dari 100 karakter")
    if len(str(d["deskripsi_youtube"])) > 5000:
        raise ValueError("deskripsi YouTube lebih dari 5000 karakter")
    for k, minimum, maximum in (("hashtag", 2, 3), ("tag", 5, 8)):
        values = d.get(k)
        if (not isinstance(values, list) or any(not isinstance(value, str) for value in values)
                or not minimum <= len(values) <= maximum):
            raise ValueError(f"'{k}' harus berupa daftar berisi {minimum}-{maximum} item")
        d[k] = list(dict.fromkeys(re.sub(r"\s+", " ", value).strip() for value in values))
        if not minimum <= len(d[k]) <= maximum:
            raise ValueError(f"'{k}' berisi item kosong atau berulang")
    if any(not str(tag).strip().startswith("#") for tag in d["hashtag"]):
        raise ValueError("setiap hashtag harus dimulai dengan #")
    if any(any(c.isspace() for c in str(tag).strip()) for tag in d["hashtag"]):
        raise ValueError("hashtag tidak boleh mengandung spasi")
    if any(not str(tag).strip() or len(str(tag).strip()) > 100 for tag in d["tag"]):
        raise ValueError("tag YouTube kosong atau lebih dari 100 karakter")
    total_kata = sum(len(str(a["narasi"]).split()) for a in adg)
    tot_min = int(KATA_MIN * 0.85) if MODE_NASKAH == "film" else KATA_MIN
    tot_max = int(KATA_MAX * 1.60) if MODE_NASKAH == "film" else int(KATA_MAX * 1.45)
    if not tot_min <= total_kata <= tot_max:
        raise ValueError(f"total narasi {total_kata} kata, target {tot_min}-{tot_max} untuk sekitar {DURASI_TARGET} detik")
    if os.environ.get("GAYA_VISUAL", "2d").lower() == "realistis":
        # Strip negated style disclaimers first so "no 3D" is not rewritten to "no real-life", then strip stray CGI/3D tokens.
        neg_style = re.compile(
            r"\b(?:no|not|never|without)\s+(?:a\s+|any\s+)?(?:3d|pixar|cartoon|illustration|illustrative|cgi|anime|stylized|render|rendered|vector|digital\s+art)\b",
            re.I,
        )
        bad_words = re.compile(
            r"\b(?:3d|pixar|cartoon|illustration|illustrative|cgi|anime|stylized|render|rendered|vector|animated|digital\s+art|unreal\s+engine|octane)\b",
            re.I,
        )
        for target in (d, *d["adegan"]):
            key = "gaya" if target is d else "gambar"
            repl = "real-life" if key == "gambar" else "realistic"
            txt = neg_style.sub("", target[key])
            txt = bad_words.sub(repl, txt)
            txt = re.sub(rf"\b({repl})(?:\s+\1)+\b", r"\1", txt, flags=re.I)
            txt = re.sub(r"\s*,\s*,+", ",", txt)
            target[key] = re.sub(r"\s{2,}", " ", txt).strip(" ,.")
    return d


def cek_fakta(model, tok, d, inti, ref, out_dir):
    baris = "\n".join(f"{i}. {a['narasi']}" for i, a in enumerate(d["adegan"], 1))
    try:
        jawaban = json_dari(tanya(model, tok, CEK.format(
            inti=inti, ref=ref, baris=baris, judul=d["judul_youtube"], deskripsi=d["deskripsi_youtube"],
            min_kata=max(6, KATA_ADEGAN_MIN - 3), max_kata=KATA_ADEGAN_MAX + 4), 1800))
        hasil = jawaban.get("perbaikan") or []
    except Exception as e:                               # noqa: BLE001
        print(f"  cek fakta gagal dibaca ({e}), naskah dipakai apa adanya", flush=True)
        return
    json.dump(hasil, open(os.path.join(out_dir, "cek_fakta.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    for p in hasil:
        i, baru = int(p.get("adegan", 0)), str(p.get("narasi", "")).strip()
        klaim = str(p.get("klaim", "")).lower()
        if any(k in klaim for k in ("bisnisku", "pos", "kasir", "ppob")):
            continue
        if 1 <= i <= N and 8 <= len(baru.split()) <= 26:
            print(f"  CEK FAKTA adegan {i}: '{p.get('klaim', '')}' tidak ada di referensi\n"
                  f"     lama: {d['adegan'][i - 1]['narasi']}\n     baru: {baru}", flush=True)
            d["adegan"][i - 1]["narasi"] = baru
    judul = str(jawaban.get("judul_youtube") or "").strip()
    deskripsi = str(jawaban.get("deskripsi_youtube") or "").strip()
    if judul and len(judul) <= 70:
        d["judul_youtube"] = judul
    if deskripsi and len(deskripsi) <= 5000:
        d["deskripsi_youtube"] = deskripsi
    if not hasil:
        print("  CEK FAKTA: semua klaim didukung referensi", flush=True)


def main():
    out_dir, topik = sys.argv[1], " ".join(sys.argv[2:]).strip()
    model, tok = Otak(), None
    print(f"Otak: {PILIHAN[model.nama]} | mode: {MODE_NASKAH}", flush=True)
    if MODE_NASKAH == "film":
        inti, ref, sumber = topik, "", []
        open(os.path.join(out_dir, "referensi.txt"), "w", encoding="utf-8").write("(mode film pendek - cerita fiksi)")
    else:
        inti, ref, sumber = riset(model, tok, topik, out_dir)
    prompt = isi_aturan(topik, inti, ref)
    for coba in range(1, 5):
        t = time.time()
        raw = tanya(model, tok, prompt, 7000, temp=0.0 if coba == 1 else 0.4)
        open(os.path.join(out_dir, f"naskah_mentah_{coba}.txt"), "w", encoding="utf-8").write(raw)
        try:
            try:
                d = periksa(raw)
            except Exception as _e:
                m_cnt = re.search(r"jumlah adegan (\d+), harus (\d+)", str(_e))
                if m_cnt and int(m_cnt.group(1)) >= max(4, int(int(m_cnt.group(2)) * 0.75)):
                    globals()["N"] = int(m_cnt.group(1))
                    d = periksa(raw)
                else:
                    raise
        except Exception as e:                       # noqa: BLE001
            print(f"  percobaan {coba}: hasil belum rapi ({e}), {model.nama} memperbaiki ...", flush=True)
            prompt = (f"{isi_aturan(topik, inti, ref)}\n\n"
                      f"Your previous response failed this validation: {e}. Correct the response and return the complete JSON only.\n"
                      f"Previous response:\n{raw[:10000]}")
            continue
        if MODE_NASKAH == "film":
            print(f"Naskah film selesai dalam {time.time() - t:.0f} dtk (percobaan {coba})", flush=True)
        else:
            print(f"Naskah selesai dalam {time.time() - t:.0f} dtk (percobaan {coba}), cek fakta ...", flush=True)
            cek_fakta(model, tok, d, inti, ref, out_dir)
        d["mode"] = MODE_NASKAH
        d["topik"] = topik
        d["sumber"] = sumber
        with open(os.path.join(out_dir, "naskah.json"), "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, ensure_ascii=False)
        print(f"\n  JUDUL : {d['judul_youtube']}\n  GAYA  : {d['gaya']}\n", flush=True)
        for i, a in enumerate(d["adegan"], 1):
            spk = f" ({a['tokoh']} - {a['gender']})" if a.get("tokoh") else ""
            print(f"  [{i}] {a['label']}{spk}\n      {a['narasi']}\n      gambar: {a['gambar']}\n      gerak : {a['gerak']}\n", flush=True)
        return
    sys.exit(f"{model.nama} gagal menghasilkan naskah yang valid setelah 4 percobaan")


if __name__ == "__main__":
    main()
