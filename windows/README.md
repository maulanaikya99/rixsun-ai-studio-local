# RIXSUN AI Studio Local untuk Windows x64

## Pasang atau perbarui

1. Unduh [ZIP Windows dari rilis windows-latest](https://github.com/maulanaikya99/rixsun-ai-studio-local/releases/download/windows-latest/RIXSUN-AI-Studio-Windows.zip). Jika rilis belum tersedia, unduh [kode sumber cabang main](https://github.com/maulanaikya99/rixsun-ai-studio-local/archive/refs/heads/main.zip).
2. Ekstrak seluruh ZIP ke folder pendek, misalnya `C:\Rixsun`. Tutup RIXSUN yang sedang berjalan, lalu klik dua kali **Install Windows.cmd**. Biarkan koneksi internet aktif.
3. Tunggu hingga pemeriksaan Python 3.12, WebView2, FFmpeg, suara, ekspor contoh, dan Ollama selesai. Pemasang memakai WinGet untuk komponen yang belum tersedia. Aplikasi akan terbuka dari pintasan **RIXSUN AI Studio Local** di Desktop.
4. Periksa **Setelan** untuk melihat RAM, GPU, VRAM, CUDA, dan profil. Model gambar atau gerak diunduh saat pertama kali digunakan. Siapkan ruang puluhan GB untuk model dan proyek. Model tambahan dapat membutuhkan lebih banyak ruang.

Instalasi berada di `%LOCALAPPDATA%\RIXSUN AI Studio`. Pembaruan mempertahankan konfigurasi di `%APPDATA%\RIXSUN AI Studio` dan video di folder keluaran. Bawaan folder hasil adalah `%USERPROFILE%\Videos\RIXSUN AI Studio`. Untuk beralih dari pilihan manual versi lama, pilih **Otomatis** pada **Setelan → Profil gambar** dan **Otak AI**.

## Deteksi otomatis

| Hasil pemeriksaan saat membuka studio | Pilihan otomatis |
|---|---|
| CUDA lulus, RAM minimal 30 GiB dan VRAM minimal 11.500 MiB | Standard, Gemma 3 12B, SDXL, gerak AI |
| CUDA lulus, RAM minimal 15 GiB dan VRAM minimal 5.600 MiB, di bawah kriteria Standard | Lite, Gemma 3 4B, SDXL Turbo, gerak AI |
| Memori lebih kecil, CUDA gagal, atau GPU NVIDIA tidak tersedia | Lite, Gemma 3 4B, SDXL Turbo, gerak kamera |

Tes CUDA menjalankan operasi kecil pada perangkat utama PyTorch. Hasilnya menunjukkan kemampuan dasar GPU. Pemakaian memori saat render tetap dipengaruhi model, resolusi, dan aplikasi lain yang aktif. Gambar pada CPU dapat memakan waktu lama. RAM 16 GB atau lebih disarankan. Instal ulang setelah mengganti GPU atau memperbarui driver jika pemasangan awal memakai PyTorch CPU.

## Produksi dan galeri

- **Film Dialog** menawarkan 30 detik dengan 4 adegan atau 55 detik dengan 8 adegan. **Series** membuat 10, 20, atau 30 episode masing-masing 60 detik. Jalankan lagi dengan sumber dan pengaturan yang sama untuk melanjutkan episode yang tertunda.
- **Shorts** membuat konten edukasi. **Reverse Story** mengadaptasi transkrip video atau audio, dengan target 30–600 detik. Hanya gunakan sumber yang boleh Anda olah. Subtitle, akses YouTube, dan riset daring bergantung pada ketersediaan layanan.
- **Gambar**, **Video AI**, dan **Upscale 2×** menyimpan hasil di dalam folder proyek. **Galeri** menampilkan proyek, foto, dan video dengan tombol untuk memutar, menggeser waktu, mengatur volume, memperbesar, dan membuka layar penuh. Gunakan panah kiri atau kanan untuk berpindah media, Spasi untuk memutar atau menjeda, dan Esc untuk keluar dari layar penuh. Jika WebView2 gagal membuka media, studio mencoba membuat salinan pratinjau sementara dengan FFmpeg. Dukungan format seperti HEIC bergantung pada codec yang tersedia. Berkas asli tetap utuh.
- Ekspor cerita menggunakan perakit yang sama dengan Mac untuk MP4 vertikal H.264 dan AAC, 1080×1920, 30 fps, musik, takarir, dan `.youtube.txt`. Aplikasi memeriksa durasi dan format hasil akhir. Video dari satu gambar mengikuti orientasi sumber dan memakai 24 fps.

## Perbedaan mesin produksi

Windows memakai Ollama, SDXL, Stable Video Diffusion, suara Windows SAPI, penempatan waktu kata berdasarkan durasi adegan, dan Lanczos untuk perbesaran. Di **Setelan**, Anda dapat memilih VoiceStudio lokal dengan profil suara sendiri, atau direktori model FLUX.1 schnell dan LTX 2.3 yang kompatibel dengan Diffusers. Bobot MLX Mac tidak dapat langsung dimuat oleh opsi ini. Ketersediaan suara bahasa Indonesia bergantung pada Windows. Jika hanya ada satu suara, semua karakter menggunakannya.

Model video dapat memerlukan izin unduh, memori GPU tambahan, dan waktu pemrosesan panjang. Jika animasi gagal, studio menampilkan peringatan dan dapat memakai gerak kamera pada adegan tersisa. Matikan **Gunakan zoom jika animasi AI gagal** jika Anda ingin menghentikan produksi saat itu. Hasil visual, suara, waktu takarir, dan fon dapat berbeda dari Mac. Untuk menonton hasil yang identik, salin MP4 akhir dari Mac, lalu pilih **Galeri → Buka media**.

## Pemeriksaan

- Jalankan `windows\diagnose.cmd` untuk menguji perangkat, pustaka, suara, dan ekspor 30 detik setelah pemasangan. Pengujian memakai gambar contoh dan suara sistem. Berkas ujinya bersifat sementara.
- Jika gagal, periksa `proses.log` atau `startup.log` di `%APPDATA%\RIXSUN AI Studio`. Log produksi bisa memuat naskah dan lokasi berkas pribadi. Periksa isinya sebelum berbagi.
- Jika peringatan menyebutkan suara, pasang suara Windows yang kompatibel dengan SAPI. Jika menyebutkan FFmpeg, periksa ketersediaan FFprobe, libx264, AAC, dan filter audio.
- Pemasang menggunakan [paket PyTorch untuk CPU atau CUDA](https://pytorch.org/get-started/previous-versions/). Informasi teknis tersedia di [dokumentasi pywebview](https://pywebview.flowrl.com/api/) dan [dokumentasi LTX di Diffusers](https://huggingface.co/docs/diffusers/en/api/pipelines/ltx2).
