#!/bin/bash
# Pilih otak (LLM) AI Studio Lokal untuk terjemah prompt & naskah konten. Pilihan disimpan di studio/otak.txt.
#   pilih_otak.sh                     menu interaktif
#   pilih_otak.sh <nama>              langsung pilih (gemma | qwen | claude | opus | opencode | genspark | deepseek)
#   pilih_otak.sh terjemah [nama]     otak khusus terjemah prompt (studio/otak_terjemah.txt); "sama" = ikut otak utama
STUDIO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYO="$(dirname "$STUDIO")/ltx-2-mlx/.venv/bin/python"
NAMA=(gemma qwen claude opus opencode genspark deepseek)
KET=("Gemma 3 12B - lokal, gratis, offline (bahasa Indonesia paling rapi)"
     "Qwen3.5 9B - lokal, gratis, offline, ringan & cepat (cocok untuk prompt Inggris)"
     "Claude Sonnet - lewat Claude Code (kuota langganan Claude)"
     "Claude Opus - lewat Claude Code (paling pintar, kuota lebih cepat habis)"
     "DeepSeek V4.1 Flash GRATIS - dari OpenCode (ada batas pemakaian harian)"
     "DeepSeek V4.1 Flash - lewat proxy Genspark (perlu kredit Genspark berbayar)"
     "DeepSeek V4.1 Flash - lewat API DeepSeek langsung (perlu saldo DeepSeek)")

BERKAS=otak.txt; JUDUL="PILIH OTAK AI STUDIO LOKAL"; GUNA="terjemah deskripsi -> prompt, dan naskah Konten Otomatis"
if [ "$1" = terjemah ]; then
    shift; BERKAS=otak_terjemah.txt; JUDUL="PILIH OTAK TERJEMAH PROMPT"; GUNA="terjemah deskripsi -> prompt (Buat Gambar & Gambar->Video)"
    NAMA=(sama "${NAMA[@]}"); KET=("Sama dengan otak utama ($("$PYO" -I "$STUDIO/otak.py" 2>/dev/null))" "${KET[@]}")
fi
SEKARANG=$(tr -d '[:space:]' 2>/dev/null < "$STUDIO/$BERKAS"); [ -z "$SEKARANG" ] && SEKARANG=$([ "$BERKAS" = otak.txt ] && echo gemma || echo sama)

pilih="$1"
if [ -z "$pilih" ]; then
    printf '\e]0;Pilih Otak AI\a'; clear
    echo "=================================================================="
    echo "  $JUDUL   (sekarang: $SEKARANG)"
    echo "  Dipakai untuk: $GUNA"
    echo "=================================================================="
    for i in "${!NAMA[@]}"; do
        tanda="  "; [ "${NAMA[$i]}" = "$SEKARANG" ] && tanda="->"
        echo " $tanda $((i + 1)). ${KET[$i]}"
    done
    echo; read -r -p "  Nomor (Enter = batal): " n
    [ -z "$n" ] && exit 0
    pilih="${NAMA[$((n - 1))]}"
    [ -n "$pilih" ] && [ "$n" -ge 1 ] 2>/dev/null || { echo "  nomor tidak dikenal"; exit 1; }
fi
[[ " ${NAMA[*]} " == *" $pilih "* ]] || { echo "  otak tidak dikenal: $pilih"; exit 1; }

if [ "$pilih" != sama ]; then
    echo; echo "  Menguji $pilih ..."
    hasil=$("$PYO" -I "$STUDIO/otak.py" tes "$pilih"); ok=$?
    echo "  $hasil"
    if [ $ok -ne 0 ]; then
        echo; echo "  Tetap dipilih: bila gagal saat dipakai, AI Studio otomatis beralih ke Gemma lokal."
    fi
fi
echo "$pilih" > "$STUDIO/$BERKAS"
echo; echo "  Otak sekarang: $pilih"
