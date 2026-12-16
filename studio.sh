#!/bin/bash
AI="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="$(dirname "$AI")"
export PATH="$AI/bin:$PATH:/opt/homebrew/bin"
STUDIO="$AI/studio"
HASIL="$ROOT/file AI studio"
LTXPY="$AI/ltx-2-mlx/.venv/bin/python"
mkdir -p "$HASIL"
WAKTU=$(date +%Y%m%d_%H%M%S)
cd "$HASIL" || exit 1

garis() { echo "=================================================================="; }
terjemah() {
    echo "[1/2] Otak '$("$LTXPY" -I "$STUDIO/otak.py" terjemah)' menerjemahkan & menyempurnakan deskripsi ..." >&2
    "$LTXPY" -I "$STUDIO/terjemah.py" "$1" "$2" 2> >(grep --line-buffered '^!!' >&2)
}
selesai() {
    garis; echo "  SELESAI dalam $(( SECONDS / 60 )) mnt $(( SECONDS % 60 )) dtk"
    echo "  Hasil tersimpan di: $1"; garis
}

jalankan_proyek() {
    local TIPE_P="$1" DURASI_P="$2" MODE_K="$3" GAYA_K="$4" TEKS_K="$5"
    local NAMA SUBDIR P
    NAMA=$(echo "$TEKS_K" | tr '\n\r\t' '   ' | LC_ALL=C sed 's/[\/:*?"<>|]/ /g' | tr -s ' ' | cut -c1-36 | sed 's/^ *//; s/ *$//')
    [ -z "$NAMA" ] && NAMA="Proyek"
    SUBDIR=$([ "$TIPE_P" = "film" ] && echo "film" || echo "konten")
    P="${PROYEK_OUT:-$HASIL/$SUBDIR/${NAMA}_${WAKTU}}"
    mkdir -p "$P"
    echo "PROYEK_DIR=$P"
    MODE_NASKAH="$TIPE_P" DURASI_TARGET="$DURASI_P" GAYA_VISUAL="$GAYA_K" PROYEK="$P" \
        bash "$STUDIO/konten/konten.sh" "$MODE_K" "$TEKS_K"
}

MODE="$1"; shift
case "$MODE" in
gambar)
    ARAH="$1"; JUMLAH="$2"; shift 2; TEKS="$*"
    case "$ARAH" in mendatar) W=1360; H=768;; kotak) W=1024; H=1024;; *) W=768; H=1360;; esac
    NAMA=$(echo "$TEKS" | tr '\n\r\t' '   ' | LC_ALL=C sed 's/[\/:*?"<>|]/ /g' | tr -s ' ' | cut -c1-30 | sed 's/^ *//; s/ *$//')
    P="${PROYEK_OUT:-$HASIL/gambar/${NAMA:-Gambar}_${WAKTU}}"
    mkdir -p "$P"; cd "$P" || exit 1
    echo "PROYEK_DIR=$P"
    garis; echo "  BUAT GAMBAR (FLUX.1 schnell)  $JUMLAH gambar, ${W}x${H}"; echo "  Deskripsi: $TEKS"; garis
    PROMPT=$(terjemah gambar "$TEKS")
    [ -z "$PROMPT" ] && PROMPT="$TEKS"
    echo "    Prompt: $PROMPT"; echo
    echo "[2/2] FLUX menggambar ($JUMLAH x ±2,5 mnt) ..."
    for i in $(seq 1 "$JUMLAH"); do
        SEED=$RANDOM
        OUT="$P/gambar_${i}.png"
        echo "    gambar $i/$JUMLAH (seed $SEED)"
        caffeinate -i "$AI/mflux-venv/bin/mflux-generate" --model "$AI/models/flux-1-schnell-mflux-q4" --base-model schnell \
            --steps 4 --width $W --height $H --seed $SEED --prompt "$PROMPT" --output "$OUT" 2>&1 | grep -vE "^\s*$" | tail -n 3
        [ -f "$OUT" ] || echo "    !! gambar $i gagal"
    done
    echo "$TEKS | $PROMPT" > "$P/prompt.txt"
    selesai "$P" ;;
video)
    GAMBAR="$1"; DETIK="$2"; shift 2; TEKS="$*"
    case "$DETIK" in 3) F=73;; 5) F=121;; *) F=97;; esac
    LEBAR=$(sips -g pixelWidth "$GAMBAR" | awk '/pixelWidth/{print $2}')
    TINGGI=$(sips -g pixelHeight "$GAMBAR" | awk '/pixelHeight/{print $2}')
    if   [ "$TINGGI" -gt $(( LEBAR * 6 / 5 )) ]; then W=576; H=1024
    elif [ "$LEBAR" -gt $(( TINGGI * 6 / 5 )) ]; then W=1024; H=576
    else W=768; H=768; fi
    NAMA=$(echo "$TEKS" | tr '\n\r\t' '   ' | LC_ALL=C sed 's/[\/:*?"<>|]/ /g' | tr -s ' ' | cut -c1-30 | sed 's/^ *//; s/ *$//')
    P="${PROYEK_OUT:-$HASIL/video/${NAMA:-Video}_${WAKTU}}"
    mkdir -p "$P"
    echo "PROYEK_DIR=$P"
    cp "$GAMBAR" "$P/sumber_$(basename "$GAMBAR")" 2>/dev/null || true
    garis; echo "  GAMBAR -> VIDEO (LTX-2.3)  ${DETIK} dtk, ${W}x${H}"; echo "  Gambar: $(basename "$GAMBAR")"
    echo "  Gerakan: $TEKS"; garis
    PROMPT=$(terjemah video "$TEKS")
    [ -z "$PROMPT" ] && PROMPT="$TEKS"
    echo "    Prompt: $PROMPT"; echo
    echo "[2/2] LTX membuat video (tahap 1 gerakan, tahap 2 menajamkan, lalu decode) ..."
    OUT="$P/video_${WAKTU}.mp4"
    cd "$AI/ltx-2-mlx" && caffeinate -i .venv/bin/ltx-2-mlx generate --distilled --no-audio --low-ram \
        --model "$AI/models/ltx-2.3-mlx-q4" --gemma "$AI/models/gemma-3-12b-it-4bit" \
        --image "$GAMBAR" -H $H -W $W -f $F --frame-rate 24 --seed $RANDOM --prompt "$PROMPT" -o "$OUT"
    [ -f "$OUT" ] && echo "$TEKS | $PROMPT" > "$P/prompt.txt" || echo "!! video gagal dibuat"
    selesai "$P" ;;
konten)
    MODE_K="$1"; shift
    case "$1" in
        2d|3d|realistis) GAYA_K="$1"; shift ;;
        *) GAYA_K="${GAYA_VISUAL:-2d}" ;;
    esac
    jalankan_proyek "edukasi" "${DURASI_TARGET:-55}" "$MODE_K" "$GAYA_K" "$*" ;;
film)
    DURASI_F="$1"; MODE_F="$2"; shift 2
    case "$1" in
        2d|3d|realistis) GAYA_F="$1"; shift ;;
        *) GAYA_F="${GAYA_VISUAL:-realistis}" ;;
    esac
    jalankan_proyek "film" "$DURASI_F" "$MODE_F" "$GAYA_F" "$*" ;;
series)
    PART_S="30"
    if [[ "$1" =~ ^[0-9]+$ ]]; then PART_S="$1"; shift; fi
    MODE_S="$1"; GAYA_S="$2"; shift 2
    SLUG_S=$(echo "$*" | tr '\n\r\t' '   ' | LC_ALL=C sed 's/[^a-zA-Z0-9 ]//g' | tr -s ' ' | cut -c1-24 | sed 's/^ *//; s/ *$//' | tr ' ' '_')
    [ -z "$SLUG_S" ] && SLUG_S="Drama"
    HASH_S=$(printf "%s" "$PART_S|$GAYA_S|$*" | shasum -a 256 | cut -c1-8)
    P="${PROYEK_OUT:-$HASIL/series/Series_${SLUG_S}_${HASH_S}}"
    mkdir -p "$P"
    echo "PROYEK_DIR=$P"
    TOTAL_PART="$PART_S" "$LTXPY" -I "$STUDIO/konten/series_runner.py" "$P" "$GAYA_S" "$MODE_S" "$*" ;;
reverse)
    MODE_R="$1"; GAYA_R="$2"; shift 2
    P="${PROYEK_OUT:-$HASIL/reverse/Reverse_${WAKTU}}"
    mkdir -p "$P"
    echo "PROYEK_DIR=$P"
    "$LTXPY" -I "$STUDIO/konten/reverse_runner.py" "$P" "$GAYA_R" "$MODE_R" "$*" ;;
otak)
    bash "$STUDIO/pilih_otak.sh" "$@" ;;
perbesar)
    P="${PROYEK_OUT:-$HASIL/perbesar/Upscale_${WAKTU}}"
    mkdir -p "$P"
    echo "PROYEK_DIR=$P"
    garis; echo "  PERBESAR GAMBAR 2x (Real-ESRGAN)  $# file"; garis
    for SRC in "$@"; do
        cp "$SRC" "$P/" 2>/dev/null || true
    done
    "$AI/mflux-venv/bin/python" -I "$STUDIO/perbesar.py" "$P"/*
    selesai "$P" ;;
*)
    echo "mode tidak dikenal: $MODE" ;;
esac
