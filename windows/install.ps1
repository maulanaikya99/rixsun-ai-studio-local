$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$env:PYTHONUTF8 = '1'
$env:PYTHONNOUSERSITE = '1'
$sourceRoot = Split-Path -Parent $PSScriptRoot
$installRoot = Join-Path $env:LOCALAPPDATA 'RIXSUN AI Studio'
$venv = Join-Path $installRoot '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$pythonw = Join-Path $venv 'Scripts\pythonw.exe'

function Install-Dependency([string]$id) {
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        throw "Untuk memasang $id, perbarui App Installer dari Microsoft Store."
    }
    Write-Host "Memasang $id..." -ForegroundColor Cyan
    & winget.exe install --id $id --exact --source winget --accept-package-agreements --accept-source-agreements --silent
    if ($LASTEXITCODE -ne 0) { throw "WinGet gagal memasang $id (kode $LASTEXITCODE). Periksa koneksi dan coba lagi." }
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User') + ';' + $env:Path
}

function Find-Python312 {
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        try {
            $result = & $launcher.Source -3.12 -c 'import sys; print(sys.executable)' 2>$null
            if ($LASTEXITCODE -eq 0 -and $result) { return $result }
        } catch {
            Write-Host 'Memeriksa lokasi Python 3.12...'
        }
    }
    foreach ($directory in @("$env:LOCALAPPDATA\Programs\Python\Python312", "$env:ProgramFiles\Python312")) {
        $candidate = Join-Path $directory 'python.exe'
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
}

function Test-WebView {
    foreach ($path in @([Environment]::GetFolderPath('ProgramFilesX86'), $env:ProgramFiles, $env:LOCALAPPDATA)) {
        if ($path -and (Test-Path "$path\Microsoft\EdgeWebView\Application\*\msedgewebview2.exe")) { return $true }
    }
    return $false
}

function Get-Hardware([switch]$Bootstrap) {
    $probe = Join-Path $PSScriptRoot 'hardware.py'
    if ($Bootstrap) { $json = & $python -X utf8 $probe --bootstrap }
    else { $json = & $python -X utf8 $probe }
    if ($LASTEXITCODE -ne 0 -or !$json) { throw 'Deteksi perangkat gagal.' }
    return ($json | ConvertFrom-Json)
}

function Install-Torch([string]$variant) {
    $url = 'https://download.pytorch.org/whl/' + $variant
    & $python -m pip install "torch==2.11.0+$variant" "torchvision==0.26.0+$variant" --index-url $url
    return
}

Write-Host 'RIXSUN AI STUDIO LOCAL | Windows' -ForegroundColor Yellow
if (-not [Environment]::Is64BitOperatingSystem -or ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64')) {
    throw 'Gunakan Windows x64 dengan prosesor Intel atau AMD.'
}
Write-Host '[1/5] Memeriksa Python, WebView2, FFmpeg, FFprobe dan Ollama'
New-Item -ItemType Directory -Force -Path $installRoot | Out-Null
if (-not (Test-Path -LiteralPath $python)) {
    $base = Find-Python312
    if (!$base) { Install-Dependency 'Python.Python.3.12'; $base = Find-Python312 }
    if (!$base) { throw 'Python 3.12 tidak ditemukan. Buka kembali pemasang setelah memasang Python.' }
    & $base -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'Gagal membuat lingkungan Python.' }
}
& $python -c 'import sys; assert sys.version_info[:2] == (3,12) and sys.maxsize > 2**32'
if ($LASTEXITCODE -ne 0) { throw "Periksa Python 3.12 x64 di $venv." }
if (-not (Test-WebView)) { Install-Dependency 'Microsoft.EdgeWebView2Runtime' }
if (-not (Test-WebView)) { throw 'Microsoft Edge WebView2 Runtime belum tersedia.' }
if (!(Get-Command ffmpeg.exe -ErrorAction SilentlyContinue) -or !(Get-Command ffprobe.exe -ErrorAction SilentlyContinue)) {
    Install-Dependency 'Gyan.FFmpeg'
}
if (!(Get-Command ollama.exe -ErrorAction SilentlyContinue)) { Install-Dependency 'Ollama.Ollama' }
Write-Host '[2/5] Mendeteksi perangkat dan memasang mesin gambar'
$hw = Get-Hardware -Bootstrap
Write-Host "RAM $($hw.ram) GB | $($hw.gpu) $($hw.vram) MB"
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Pembaruan pip gagal.' }
$useGPU = ($hw.vram -gt 0)
if ($useGPU) {
    Install-Torch 'cu128'
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'Pemasangan CUDA gagal. Melanjutkan dengan CPU.'
        $useGPU = $false
    }
}
if (!$useGPU) {
    Install-Torch 'cpu'
    if ($LASTEXITCODE -ne 0) { throw 'Pemasangan PyTorch CPU gagal.' }
}
& $python -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Gagal memasang pustaka RIXSUN.' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Pustaka Python tidak cocok. Periksa laporan pip di atas.' }
$hw = Get-Hardware
Write-Host "Profil otomatis $($hw.profile) | CUDA $($hw.cuda) | $($hw.brain_model)" -ForegroundColor Cyan
if ($useGPU -and !$hw.cuda) { Write-Warning 'Tes CUDA gagal. Mode CPU aktif. Periksa driver NVIDIA.' }

Push-Location -LiteralPath $sourceRoot
try {
    Write-Host '[3/5] Uji pustaka, suara, pemutar dan ekspor video'
    & $python -X utf8 -c 'import webview, win32com.client, torch, torchvision, yt_dlp, faster_whisper; from diffusers import StableDiffusionXLPipeline, StableVideoDiffusionPipeline; from windows import app, pipeline; pipeline.check_tools()'
    if ($LASTEXITCODE -ne 0) { throw 'Pemeriksaan pustaka atau FFmpeg gagal.' }
    & $python -X utf8 -m windows.selftest --voice
    if ($LASTEXITCODE -ne 0) { throw 'Ekspor uji gagal. Periksa suara Windows, FFmpeg dan log di atas.' }
    Write-Host '[4/5] Menyiapkan model naskah lokal'
    & $python -X utf8 -c 'from windows import brain, app; h=app.detect(); c=app.resolved(app.read_settings(h),h); brain.ensure_model(c[''brain_model''],brain.Otak().base_url)'
    if ($LASTEXITCODE -ne 0) { throw 'Ollama gagal menyiapkan model. Periksa koneksi dan penyimpanan.' }
} finally {
    Pop-Location
}

Write-Host '[5/5] Menyimpan aplikasi dan membuat pintasan'
if ($installRoot -ne $sourceRoot) {
    foreach ($dir in @('windows','konten')) {
        $dest = Join-Path $installRoot $dir
        New-Item -Path $dest -ItemType Directory -Force | Out-Null
        $folder = Join-Path $sourceRoot $dir
        if ($dir -eq 'windows') {
            Get-ChildItem -LiteralPath $folder -File | Where-Object { $_.Extension -in '.py','.ps1','.cmd','.txt','.md','.ico' } | Copy-Item -Destination $dest -Force
            Copy-Item -LiteralPath (Join-Path $folder 'ui') -Destination $dest -Recurse -Force
        } else {
            foreach ($file in 'lafal','naskah','musik','rakit','series_runner','reverse_runner','youtube_engine') {
                Copy-Item -LiteralPath (Join-Path $folder "$file.py") -Destination $dest -Force
            }
        }
    }
}
$shortcutPath = Join-Path ([Environment]::GetFolderPath('Desktop')) 'RIXSUN AI Studio Local.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = '-X utf8 -m windows.app'
$shortcut.WorkingDirectory = $installRoot
$shortcut.IconLocation = "$installRoot\windows\Rixsun.ico,0"
$shortcut.Save()
Write-Host "Selesai. Lokasi aplikasi $installRoot" -ForegroundColor Green
Write-Host 'Model gambar akan diunduh saat pertama digunakan.'
Start-Process -FilePath $pythonw -ArgumentList '-X utf8 -m windows.app' -WorkingDirectory $installRoot
