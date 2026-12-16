// RIXSUN AI STUDIO LOCAL - Studio workspace
import SwiftUI
import AppKit
import ImageIO
import AVFoundation
import CoreImage
import UniformTypeIdentifiers

let KONFIG = NSHomeDirectory() + "/Library/Application Support/RIXSUN AI Studio/root.txt"
let BAWAAN = "/Volumes/ikya MSI/AI"
let SETUP_SH = (Bundle.main.resourcePath ?? "") + "/payload/setup.sh"
let REPO = "https://github.com/maulanaikya99/rixsun-ai-studio-local"
let DONASI_URL = "https://raw.githubusercontent.com/maulanaikya99/rixsun-ai-studio-local/main/donasi.json"
let VERSI = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "3.5"

func lokasiAI() -> String {
    let t = (try? String(contentsOfFile: KONFIG, encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    return t.isEmpty ? BAWAAN : t
}
var AI = lokasiAI()
var STUDIO: String { AI + "/studio" }
var STUDIO_SH: String { STUDIO + "/studio.sh" }
var PY: String { AI + "/ltx-2-mlx/.venv/bin/python" }
var HASIL: String { (AI as NSString).deletingLastPathComponent + "/file AI studio" }

var BAHASA: String = {
    if let b = UserDefaults.standard.string(forKey: "bahasa") { return b }
    return (Locale.preferredLanguages.first ?? "en").hasPrefix("id") ? "id" : "en"
}()
func T(_ id: String, _ en: String) -> String { BAHASA == "en" ? en : id }

// MARK: - Models & Script Inspector Data

// MARK: - Rixsun video transport

// Normal playback uses an unadorned video layer. The controls belong to the studio.
private struct MovieSurface: NSViewRepresentable {
    let player: AVPlayer
    final class Screen: NSView {
        let movie = AVPlayerLayer()
        override init(frame: NSRect) {
            super.init(frame: frame)
            movie.videoGravity = .resizeAspect
            layer = movie
            wantsLayer = true
        }
        required init?(coder: NSCoder) { nil }
    }
    func makeNSView(context: Context) -> Screen { Screen(frame: .zero) }
    func updateNSView(_ view: Screen, context: Context) {
        if view.movie.player !== player { view.movie.player = player }
    }
    static func dismantleNSView(_ view: Screen, coordinator: ()) { view.movie.player = nil }
}

// Some Macs cannot present an accelerated video surface. Stream only the picture
// through the studio's existing FFmpeg in that case. The player remains the audio clock.
private final class FrameStream {
    static var executable: URL? {
        let paths = [AI + "/bin/ffmpeg", "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"]
        return paths.first(where: { FileManager.default.isExecutableFile(atPath: $0) }).map { URL(fileURLWithPath: $0) }
    }
    private let job = Process()
    private let pipe = Pipe()
    private var task: Task<Void, Never>?

    func start(url: URL, start: Double, clock: AVPlayer, display: @escaping (Data?) -> Void) throws {
        guard let binary = Self.executable else { throw CocoaError(.fileNoSuchFile) }
        job.executableURL = binary
        job.arguments = ["-nostdin", "-loglevel", "error", "-ss", String(start), "-protocol_whitelist", "file,pipe",
                         "-i", url.path, "-map", "0:v:0", "-an", "-sn", "-vf",
                         "fps=30,scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease",
                         "-threads", "2", "-q:v", "3", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"]
        job.standardOutput = pipe
        job.standardError = FileHandle.nullDevice
        try job.run()
        let reader = pipe.fileHandleForReading
        task = Task.detached(priority: .userInitiated) {
            defer { try? reader.close() }
            var buffer = Data()
            var frame = 0
            let end = Data([0xff, 0xd9])
            while !Task.isCancelled {
                let target = start + Double(frame) / 30
                while !Task.isCancelled && clock.currentTime().seconds + 0.015 < target {
                    try? await Task.sleep(nanoseconds: 12_000_000)
                }
                if Task.isCancelled { return }
                if let marker = buffer.range(of: end) {
                    let bytes = buffer.subdata(in: buffer.startIndex..<marker.upperBound)
                    buffer.removeSubrange(buffer.startIndex..<marker.upperBound)
                    if frame == 0 || target + 0.055 >= clock.currentTime().seconds {
                        await MainActor.run { display(bytes) }
                    }
                    frame += 1
                } else if buffer.count < 12_000_000, let bytes = try? reader.read(upToCount: 65536), !bytes.isEmpty {
                    buffer.append(bytes)
                } else {
                    if frame == 0 && !Task.isCancelled { await MainActor.run { display(nil) } }
                    return
                }
            }
        }
    }
    func stop() {
        task?.cancel()
        if job.isRunning { job.terminate() }
    }
    deinit { stop() }
}

private final class Playback: ObservableObject {
    @Published private(set) var player = AVPlayer()
    @Published private(set) var time = 0.0
    @Published private(set) var duration = 0.0
    @Published private(set) var playing = false
    @Published private(set) var software = false
    @Published private(set) var frame: NSImage?
    @Published private(set) var failed = false
    @Published var level: Double = 0.85 {
        didSet { player.volume = Float(level) }
    }
    @Published var muted = false {
        didSet { player.isMuted = muted }
    }
    private var url: URL?
    private var observation: NSKeyValueObservation?
    private var tick: Any?
    private var ended: NSObjectProtocol?
    private var stream: FrameStream?
    private var seekID = 0

    func load(_ file: URL) {
        guard url != file else { return }
        stop()
        url = file
        install(file, start: 0, resume: false)
    }

    private func install(_ file: URL, start: Double, resume: Bool) {
        let item = AVPlayerItem(url: file)
        let clock = AVPlayer(playerItem: item)
        clock.volume = Float(level)
        clock.isMuted = muted
        player = clock
        observation = item.observe(\.status, options: [.initial, .new]) { [weak self] current, _ in
            DispatchQueue.main.async { [weak self] in
                guard let self, self.player.currentItem === current else { return }
                if current.status == .readyToPlay {
                    let seconds = current.duration.seconds
                    self.duration = seconds.isFinite ? max(0, seconds) : 0
                    if self.software {
                        self.seek(start)
                        if resume { self.play() }
                    }
                } else if current.status == .failed {
                    guard !self.software else { self.unavailable(); return }
                    let position = self.time, restart = self.playing
                    self.detach()
                    self.software = true
                    self.install(file, start: position, resume: restart)
                }
            }
        }
        tick = clock.addPeriodicTimeObserver(forInterval: CMTime(value: 1, timescale: 8), queue: .main) { [weak self, weak clock] t in
            guard let self, self.player === clock, t.seconds.isFinite else { return }
            self.time = max(0, t.seconds)
        }
        ended = NotificationCenter.default.addObserver(forName: .AVPlayerItemDidPlayToEndTime, object: item, queue: .main) { [weak self] _ in
            self?.pause()
            if let self { self.time = self.duration }
        }
    }

    func seek(_ value: Double) {
        guard duration > 0 else { return }
        let position = max(0, min(value, duration))
        time = position
        seekID += 1
        let request = seekID
        let target = CMTime(seconds: position, preferredTimescale: 600)
        player.seek(to: target, toleranceBefore: .zero, toleranceAfter: .zero) { [weak self] complete in
            DispatchQueue.main.async {
                guard let self, request == self.seekID, complete, self.software, let file = self.url else { return }
                self.stream?.stop()
                let stream = FrameStream()
                self.stream = stream
                do {
                    try stream.start(url: file, start: min(position, max(0, self.duration - 0.1)), clock: self.player) { [weak self] data in
                        guard let self, self.seekID == request else { return }
                        if let data, let image = NSImage(data: data) { self.frame = image }
                        else { self.unavailable() }
                    }
                } catch { self.unavailable() }
            }
        }
    }

    func play() {
        guard !failed else { return }
        if duration > 0 && time >= duration - 0.03 { seek(0) }
        player.play()
        playing = true
    }
    func pause() { player.pause(); playing = false }
    private func unavailable() {
        pause()
        stream?.stop()
        failed = true
    }
    private func detach() {
        seekID += 1
        stream?.stop()
        stream = nil
        observation = nil
        player.pause()
        if let tick { player.removeTimeObserver(tick) }
        tick = nil
        if let ended { NotificationCenter.default.removeObserver(ended) }
        ended = nil
        player.replaceCurrentItem(with: nil)
    }
    func stop() {
        detach()
        url = nil
        time = 0
        duration = 0
        frame = nil
        playing = false
        software = false
        failed = false
    }
    deinit { detach() }
}

struct AdeganNaskah: Identifiable, Hashable {
    let id: Int
    let tokoh: String
    let gender: String
    let dialog: String
    let visual: String
}

struct NaskahLive: Equatable, Hashable {
    let judul: String
    let adegan: [AdeganNaskah]
}

enum Alat: String, CaseIterable, Identifiable {
    case film, series, reverse, konten, gambar, video, perbesar, galeri, otak, pengaturan, dukung
    var id: String { rawValue }
    var judul: String {
        switch self {
        case .film: return T("Film Dialog", "Dialogue Film")
        case .series: return T("Series", "Series")
        case .reverse: return T("Reverse Story", "Reverse Story")
        case .konten: return T("Shorts", "Shorts")
        case .gambar: return T("Gambar", "Images")
        case .video: return T("Video AI", "Image to Video")
        case .perbesar: return T("Upscale 2×", "Upscale")
        case .galeri: return T("Galeri", "Gallery")
        case .otak: return T("Otak AI", "AI Brain")
        case .pengaturan: return T("Setelan", "Settings")
        case .dukung: return T("Dukung", "Support")
        }
    }
    var judulPanjang: String {
        switch self {
        case .film: return T("Studio Film Dialog", "Dialogue Film Studio")
        case .series: return T("Series Episodik YouTube", "Episodic YouTube Series")
        case .reverse: return T("Reverse Story", "Reverse Story")
        case .konten: return T("Kreator Konten Shorts", "YouTube Shorts Creator")
        case .gambar: return T("Generator Visual FLUX", "FLUX Visual Generator")
        case .video: return T("Animator Gambar LTX-2.3", "LTX-2.3 Image Animator")
        case .perbesar: return T("Peningkat Resolusi 2× HD", "2× HD Resolution Upscaler")
        case .galeri: return T("Arsip & Galeri Studio", "Studio Archive & Gallery")
        case .otak: return T("Konfigurasi Otak LLM", "LLM Brain Configuration")
        case .pengaturan: return T("Pengaturan Sistem", "System Preferences")
        case .dukung: return T("Apresiasi Developer", "Support Developer")
        }
    }
    var sub: String {
        switch self {
        case .film: return T("Buat film dengan dialog dan suara otomatis untuk setiap karakter.", "Create a film with dialogue and automatic voices for each character.")
        case .series: return T("Susun episode bersambung dari ide cerita atau video referensi.", "Create a series from a story idea or a reference video.")
        case .reverse: return T("Buat cerita baru mengikuti alur dan durasi video YouTube.", "Reimagine a YouTube story with new characters and the same duration.")
        case .konten: return T("Buat video vertikal 9:16 dari satu topik edukasi.", "Turn an educational topic into a vertical 9:16 video.")
        case .gambar: return T("Render ilustrasi 2D, 3D, atau foto realistis secara lokal", "Render 2D, 3D, or photorealistic images locally")
        case .video: return T("Hidupkan gambar diam menjadi klip bergerak sinematik", "Bring still images to life with cinematic motion")
        case .perbesar: return T("Tajamkan detail gambar 2 kali lipat menggunakan Real-ESRGAN", "Sharpen image details 2× using Real-ESRGAN")
        case .galeri: return T("Putar ulang semua video, audio dialog, dan aset tersimpan", "Replay all saved videos, dialogue audio, and visual assets")
        case .otak: return T("Pilih model kecerdasan buatan penulis naskah & prompt", "Choose the AI language model for scripts & prompts")
        case .pengaturan: return T("Bahasa antarmuka, direktori penyimpanan, dan pembaruan", "Interface language, storage paths, and updates")
        case .dukung: return T("Bantu pengembangan RIXSUN AI Studio Local terus berlanjut", "Support ongoing development of RIXSUN AI Studio Local")
        }
    }
    var ikon: String {
        switch self {
        case .film: return "play.rectangle.on.rectangle"
        case .series: return "rectangle.stack"
        case .reverse: return "arrow.triangle.branch"
        case .konten: return "play.square.stack"
        case .gambar: return "photo"
        case .video: return "video"
        case .perbesar: return "arrow.up.left.and.arrow.down.right"
        case .galeri: return "square.grid.2x2"
        case .otak: return "cpu.fill"
        case .pengaturan: return "gearshape"
        case .dukung: return "heart"
        }
    }

}

struct OtakInfo: Identifiable {
    let id: String, nama: String, ikon: String, warna: Color
    var sub: String {
        switch id {
        case "gemma": return T("Lokal · Offline · Bahasa Indonesia paling natural", "Local · Offline · Most natural Indonesian")
        case "qwen": return T("Lokal · Ringan & 1,5× lebih cepat", "Local · Light & 1.5× faster")
        case "claude": return T("Claude Code · Cepat & presisi tinggi", "Claude Code · Fast & high precision")
        case "opus": return T("Claude Code · Kualitas skenario terbaik", "Claude Code · Best script quality")
        case "opencode": return T("OpenCode · Gratis dengan batas harian", "OpenCode · Free with daily quota")
        case "genspark": return T("Genspark · Memerlukan kredit aktif", "Genspark · Requires active credits")
        default: return T("DeepSeek API · Menggunakan saldo API", "DeepSeek API · Uses API balance")
        }
    }
}

let DAFTAR_OTAK = [
    OtakInfo(id: "gemma", nama: "Gemma 3 12B", ikon: "cpu.fill", warna: .green),
    OtakInfo(id: "qwen", nama: "Qwen3.5 9B", ikon: "hare.fill", warna: .cyan),
    OtakInfo(id: "claude", nama: "Claude Sonnet", ikon: "staroflife.fill", warna: .orange),
    OtakInfo(id: "opus", nama: "Claude Opus", ikon: "crown.fill", warna: .yellow),
    OtakInfo(id: "opencode", nama: "DeepSeek V4.1", ikon: "sparkles", warna: .mint),
    OtakInfo(id: "genspark", nama: "Genspark", ikon: "globe.asia.australia.fill", warna: .purple),
    OtakInfo(id: "deepseek", nama: "DeepSeek API", ikon: "key.fill", warna: .blue),
]

struct Dompet: Codable, Hashable { var nama: String; var jaringan: String; var alamat: String }
struct Donasi: Codable { var saweria: String = ""; var crypto: [Dompet] = [] }
enum Uji: Equatable { case belum, jalan, ok(String), gagal(String) }

struct HasilProyek: Identifiable, Hashable {
    let id = UUID()
    let kategori: String
    let nama: String
    let tanggal: Date
    let folder: URL
    let videoURL: URL?
    let audioURL: URL?
    let gambarURLs: [URL]
    let metadataText: String?
    let naskah: NaskahLive?
}

func q(_ s: String) -> String { "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'" }

func parseNaskahJSON(at dirURL: URL) -> NaskahLive? {
    let jsonURL = dirURL.appendingPathComponent("naskah.json")
    guard let data = try? Data(contentsOf: jsonURL),
          let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
          let list = obj["adegan"] as? [[String: Any]] else { return nil }

    let judul = (obj["judul"] as? String) ?? dirURL.lastPathComponent
    var items: [AdeganNaskah] = []
    for (idx, a) in list.enumerated() {
        let tokoh = (a["tokoh"] as? String) ?? (a["pembicara"] as? String) ?? (a["karakter"] as? String) ?? T("Narator", "Narrator")
        let gender = (a["gender"] as? String) ?? (a["jenis_kelamin"] as? String) ?? "netral"
        let dialog = (a["narasi"] as? String) ?? ""
        let visual = (a["visual"] as? String) ?? ""
        items.append(AdeganNaskah(id: idx + 1, tokoh: tokoh, gender: gender, dialog: dialog, visual: visual))
    }
    return items.isEmpty ? nil : NaskahLive(judul: judul, adegan: items)
}

final class Studio: ObservableObject {
    @Published var alat: Alat = .film
    @Published var bahasa: String = BAHASA {
        didSet { BAHASA = bahasa; UserDefaults.standard.set(bahasa, forKey: "bahasa") }
    }
    @Published var otak: String = "gemma"
    @Published var otakTerjemah: String = "sama"
    @Published var uji: [String: Uji] = [:]
    @Published var ssd = false
    @Published var pesan: String? = nil
    @Published var pesanError = false

    // Input Studio
    @Published var fCerita = ""
    @Published var fDurasi = 30
    @Published var fGaya = "realistis"
    @Published var fCepat = false

    @Published var sSumber = ""
    @Published var sPart = 30
    @Published var sGaya = "realistis"
    @Published var sCepat = false

    @Published var rLink = ""
    @Published var rGaya = "realistis"
    @Published var rCepat = false

    @Published var topik = ""
    @Published var cepat = false
    @Published var gayaVisual = "realistis"

    @Published var gTeks = ""
    @Published var arah = "tegak"
    @Published var jumlah = 2

    @Published var vGambar: URL? = nil
    @Published var vTeks = ""
    @Published var detik = 4

    @Published var files: [URL] = []

    // Status Proses & Live Script Inspector
    @Published var sedangJalan = false
    @Published var alatJalan: Alat? = nil
    @Published var tahapIndeks = 1
    @Published var tahapTotal = 5
    @Published var tahapLabel = ""
    @Published var seriesPartStatus = ""
    @Published var logTerbaru = ""
    @Published var progres: Double = 0.0
    @Published var waktuMulai: Date? = nil
    @Published var naskahBerjalan: NaskahLive? = nil
    @Published var hasilTerakhir: [Alat: HasilProyek] = [:]
    @Published var semuaProyek: [HasilProyek] = []
    @Published var proyekDipilihGaleri: HasilProyek? = nil
    @Published var audioSedangMain = false
    private var prosesAktif: Process? = nil
    private var audioPlayer: AVAudioPlayer? = nil

    // Sistem & Donasi
    @Published var pernahPasang = false
    @Published var pasangUlang = false
    @Published var lokasiPasang = NSHomeDirectory() + "/RIXSUN AI Studio"
    @Published var pVideo = true
    @Published var pKonten = true
    @Published var donasi = Donasi()
    @Published var cekVersi: String? = nil
    @Published var versiBaru: String? = nil

    init() {
        segarkan()
        if let u = Bundle.main.url(forResource: "donasi", withExtension: "json"), let d = try? Data(contentsOf: u),
           let v = try? JSONDecoder().decode(Donasi.self, from: d) { donasi = v }
        muatDonasi()
        muatSemuaProyek()
    }

    func segarkan() {
        AI = lokasiAI()
        ssd = FileManager.default.fileExists(atPath: STUDIO_SH)
        pernahPasang = FileManager.default.fileExists(atPath: KONFIG) || AI == BAWAAN && FileManager.default.fileExists(atPath: "/Volumes/ikya MSI")
        let t = (try? String(contentsOfFile: STUDIO + "/otak.txt", encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "gemma"
        otak = DAFTAR_OTAK.contains { $0.id == t } ? t : "gemma"
        let tt = (try? String(contentsOfFile: STUDIO + "/otak_terjemah.txt", encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "sama"
        otakTerjemah = DAFTAR_OTAK.contains { $0.id == tt } ? tt : "sama"
    }

    var otakAktif: OtakInfo { DAFTAR_OTAK.first { $0.id == otak } ?? DAFTAR_OTAK[0] }

    func pilihOtak(_ id: String) {
        try? (id + "\n").write(toFile: STUDIO + "/otak.txt", atomically: true, encoding: .utf8)
        otak = id
        if id != "gemma", uji[id] == nil || uji[id] == .belum { tes(id) }
    }

    func tes(_ id: String) {
        if id == "gemma" { uji[id] = .ok(T("Siap · Lokal Mac", "Ready · Local Mac")); return }
        uji[id] = .jalan
        DispatchQueue.global().async {
            let p = Process()
            p.executableURL = URL(fileURLWithPath: PY)
            p.arguments = ["-I", STUDIO + "/otak.py", "tes", id]
            let pipe = Pipe(); p.standardOutput = pipe; p.standardError = pipe
            var hasil = Uji.gagal(T("Gagal menguji", "Test failed"))
            if (try? p.run()) != nil {
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                p.waitUntilExit()
                let s = String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
                let baris = s.components(separatedBy: "\n").last ?? s
                hasil = p.terminationStatus == 0 ? .ok(baris) : .gagal(baris.replacingOccurrences(of: "GAGAL: ", with: ""))
            }
            DispatchQueue.main.async { self.uji[id] = hasil }
        }
    }

    func jalankan(_ args: [String]) {
        guard !sedangJalan else {
            tampil(T("Tunggu proses aktif selesai dulu", "Wait for active process to finish"), error: true)
            return
        }
        let targetAlat = self.alat
        let is5Step = (targetAlat == .konten || targetAlat == .film || targetAlat == .series || targetAlat == .reverse)
        sedangJalan = true
        alatJalan = targetAlat
        tahapIndeks = 1
        seriesPartStatus = ""
        tahapTotal = is5Step ? 5 : 2
        progres = 0.06
        waktuMulai = Date()
        naskahBerjalan = nil
        tahapLabel = is5Step ? T("Menulis Naskah & Dialog…", "Writing Script & Dialogue…") : T("Menyusun Prompt AI…", "Crafting AI Prompt…")
        logTerbaru = ""
        hentiAudio()

        DispatchQueue.global(qos: .userInitiated).async {
            let p = Process()
            p.executableURL = URL(fileURLWithPath: "/bin/bash")
            p.arguments = [STUDIO_SH] + args
            let pipe = Pipe()
            p.standardOutput = pipe
            p.standardError = pipe
            self.prosesAktif = p

            var folderProyek = ""
            var buffer = ""

            pipe.fileHandleForReading.readabilityHandler = { handle in
                let data = handle.availableData
                guard !data.isEmpty, let chunk = String(data: data, encoding: .utf8) else { return }
                buffer += chunk
                let lines = buffer.components(separatedBy: .newlines)
                buffer = lines.last ?? ""
                for rawLine in lines.dropLast() {
                    let line = rawLine.trimmingCharacters(in: .whitespacesAndNewlines)
                    if line.isEmpty || line.hasPrefix("===") { continue }
                    if line.hasPrefix("PROYEK_DIR=") {
                        folderProyek = String(line.dropFirst("PROYEK_DIR=".count))
                        continue
                    }
                    if line.hasPrefix("SERIES_PART=") {
                        let rawPart = String(line.dropFirst("SERIES_PART=".count))
                        let pcs = rawPart.components(separatedBy: "|")
                        let numPart = pcs.first ?? ""
                        let titlePart = pcs.count > 1 ? pcs[1] : ""
                        let infoStr = titlePart.isEmpty
                            ? T("Sedang Render Part \(numPart)", "Rendering Part \(numPart)")
                            : T("Sedang Render Part \(numPart) — \(titlePart)", "Rendering Part \(numPart) — \(titlePart)")
                        DispatchQueue.main.async {
                            self.seriesPartStatus = infoStr
                            self.naskahBerjalan = nil
                            self.progres = 0.08
                        }
                        continue
                    }
                    // Cek apakah naskah.json sudah terbit (termasuk di subfolder Part_XX)
                    var parsedScript: NaskahLive? = nil
                    if !folderProyek.isEmpty && self.naskahBerjalan == nil {
                        let rootURL = URL(fileURLWithPath: folderProyek)
                        parsedScript = parseNaskahJSON(at: rootURL)
                        if parsedScript == nil, let subs = try? FileManager.default.contentsOfDirectory(at: rootURL, includingPropertiesForKeys: nil) {
                            for sub in subs.sorted(by: { $0.lastPathComponent > $1.lastPathComponent }) where sub.lastPathComponent.hasPrefix("Part_") {
                                if let found = parseNaskahJSON(at: sub) {
                                    parsedScript = found
                                    break
                                }
                            }
                        }
                    }

                    DispatchQueue.main.async {
                        if let ps = parsedScript { self.naskahBerjalan = ps }
                        self.logTerbaru = line
                        if line.contains("[1/5]") { self.tahapIndeks = 1; self.progres = 0.14; self.tahapLabel = T("Menulis Naskah & Dialog Karakter", "Writing Character Dialogue Script") }
                        else if line.contains("[2/5]") { self.tahapIndeks = 2; self.progres = 0.34; self.tahapLabel = T("Merekam Suara Pria & Wanita", "Synthesizing Male & Female Voices") }
                        else if line.contains("[3/5]") { self.tahapIndeks = 3; self.progres = 0.56; self.tahapLabel = T("Merender Adegan Visual (FLUX)", "Rendering Visual Scenes (FLUX)") }
                        else if line.contains("[4/5]") { self.tahapIndeks = 4; self.progres = 0.78; self.tahapLabel = T("Menganimasikan Gerak Video (LTX)", "Animating Video Motion (LTX)") }
                        else if line.contains("[5/5]") { self.tahapIndeks = 5; self.progres = 0.93; self.tahapLabel = T("Merakit Video Final & Subtitle", "Assembling Final Video & Subtitles") }
                        else if line.contains("take ") || line.contains("gambar ") || line.contains("klip ") { self.progres = min(0.91, self.progres + 0.015) }
                        else if line.contains("[1/2]") { self.tahapIndeks = 1; self.progres = 0.28; self.tahapLabel = T("Menyusun Prompt AI", "Crafting AI Prompt") }
                        else if line.contains("[2/2]") { self.tahapIndeks = 2; self.progres = 0.68; self.tahapLabel = T("Merender Output Studio", "Rendering Studio Output") }
                    }
                }
            }

            do {
                try p.run()
                p.waitUntilExit()
            } catch {
                DispatchQueue.main.async {
                    self.sedangJalan = false
                    self.alatJalan = nil
                    self.tampil(T("Gagal menjalankan proses", "Failed to start process"), error: true)
                }
                return
            }

            pipe.fileHandleForReading.readabilityHandler = nil
            let exitCode = p.terminationStatus

            DispatchQueue.main.async {
                self.prosesAktif = nil
                self.sedangJalan = false
                self.alatJalan = nil
                if exitCode == 0, !folderProyek.isEmpty {
                    self.progres = 1.0
                    let item = self.bacaProyek(kategori: targetAlat.rawValue, dirURL: URL(fileURLWithPath: folderProyek))
                    self.hasilTerakhir[targetAlat] = item
                    self.muatSemuaProyek()
                    self.tampil(T("Produksi selesai! Diputar di panggung kanan.", "Production complete! Ready on stage."))
                } else {
                    let msg = self.logTerbaru.isEmpty ? T("Proses berhenti atau gagal.", "Process stopped or failed.") : self.logTerbaru
                    self.tampil(msg, error: true)
                }
            }
        }
    }

    func hentikanProses() {
        prosesAktif?.terminate()
        prosesAktif = nil
        sedangJalan = false
        alatJalan = nil
        tampil(T("Proses dibatalkan.", "Process cancelled."), error: true)
    }

    func bacaProyek(kategori: String, dirURL: URL) -> HasilProyek {
        let fm = FileManager.default
        let isiUtama = (try? fm.contentsOfDirectory(at: dirURL, includingPropertiesForKeys: [.creationDateKey], options: [.skipsHiddenFiles])) ?? []
        let tgl = (try? dirURL.resourceValues(forKeys: [.creationDateKey]).creationDate) ?? Date()
        let videoURL = isiUtama.first { $0.pathExtension.lowercased() == "mp4" }
        let metaURL = isiUtama.first { $0.lastPathComponent.hasSuffix(".youtube.txt") }
        let metaText = metaURL.flatMap { try? String(contentsOf: $0, encoding: .utf8) }
        let audioPath = dirURL.appendingPathComponent("suara/narasi.wav")
        let audioURL = fm.fileExists(atPath: audioPath.path) ? audioPath : nil
        let naskah = parseNaskahJSON(at: dirURL)

        var gambarList: [URL] = []
        let adeganDir = dirURL.appendingPathComponent("adegan")
        if let adeganIsi = try? fm.contentsOfDirectory(at: adeganDir, includingPropertiesForKeys: nil, options: [.skipsHiddenFiles]) {
            gambarList = adeganIsi.filter { ["png", "jpg", "jpeg"].contains($0.pathExtension.lowercased()) }.sorted { $0.lastPathComponent < $1.lastPathComponent }
        }
        if gambarList.isEmpty {
            gambarList = isiUtama.filter { ["png", "jpg", "jpeg"].contains($0.pathExtension.lowercased()) }.sorted { $0.lastPathComponent < $1.lastPathComponent }
        }

        return HasilProyek(
            kategori: kategori,
            nama: dirURL.lastPathComponent,
            tanggal: tgl,
            folder: dirURL,
            videoURL: videoURL,
            audioURL: audioURL,
            gambarURLs: gambarList,
            metadataText: metaText,
            naskah: naskah
        )
    }

    func muatSemuaProyek() {
        let fm = FileManager.default
        let baseURL = URL(fileURLWithPath: HASIL)
        var list: [HasilProyek] = []
        for kat in ["film", "series", "reverse", "konten", "gambar", "video", "perbesar"] {
            let katURL = baseURL.appendingPathComponent(kat)
            if let dirs = try? fm.contentsOfDirectory(at: katURL, includingPropertiesForKeys: [.isDirectoryKey], options: [.skipsHiddenFiles]) {
                for d in dirs {
                    if (try? d.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true {
                        list.append(bacaProyek(kategori: kat, dirURL: d))
                    }
                }
            }
        }
        semuaProyek = list.sorted { $0.tanggal > $1.tanggal }
        if proyekDipilihGaleri == nil { proyekDipilihGaleri = semuaProyek.first }
    }

    func toggleAudio(_ url: URL) {
        if audioSedangMain { hentiAudio(); return }
        do {
            audioPlayer = try AVAudioPlayer(contentsOf: url)
            audioPlayer?.play()
            audioSedangMain = true
        } catch { tampil(T("Gagal memutar audio", "Could not play audio"), error: true) }
    }

    func hentiAudio() {
        audioPlayer?.stop(); audioPlayer = nil; audioSedangMain = false
    }

    func pasang() {
        var paket = ["dasar"]
        if pVideo || pKonten { paket.append("video") }
        if pKonten { paket.append("konten") }
        let cmd = "#!/bin/bash\nrm -f \"$0\"\nbash " + ([SETUP_SH, lokasiPasang] + paket).map(q).joined(separator: " ") + "\n"
        let url = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("AI Studio Install.command")
        try? cmd.write(to: url, atomically: true, encoding: .utf8)
        try? FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: url.path)
        NSWorkspace.shared.open(url)
    }

    func tampil(_ s: String, error: Bool = false) {
        withAnimation(.spring(response: 0.35, dampingFraction: 0.8)) {
            pesan = s; pesanError = error
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 4.5) {
            withAnimation { if self.pesan == s { self.pesan = nil } }
        }
    }

    func salin(_ teks: String, _ info: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(teks, forType: .string)
        tampil(info)
    }

    func muatDonasi() {
        guard let u = URL(string: DONASI_URL) else { return }
        URLSession.shared.dataTask(with: URLRequest(url: u, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10)) { d, _, _ in
            guard let d, let v = try? JSONDecoder().decode(Donasi.self, from: d) else { return }
            DispatchQueue.main.async { self.donasi = v }
        }.resume()
    }

    func cekPembaruan() {
        cekVersi = T("Memeriksa…", "Checking…"); versiBaru = nil
        guard let u = URL(string: "https://api.github.com/repos/maulanaikya99/rixsun-ai-studio-local/releases/latest") else { return }
        URLSession.shared.dataTask(with: u) { d, _, _ in
            let tag = (d.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] })?["tag_name"] as? String
            DispatchQueue.main.async {
                guard let tag else { self.cekVersi = T("Gagal memeriksa", "Check failed"); return }
                let baru = tag.hasPrefix("v") ? String(tag.dropFirst()) : tag
                if baru.compare(VERSI, options: .numeric) == .orderedDescending {
                    self.versiBaru = baru; self.cekVersi = T("Versi \(baru) tersedia", "Version \(baru) available")
                } else { self.cekVersi = T("Versi terbaru", "Up to date") }
            }
        }.resume()
    }
}


// MARK: - Studio palette and shared controls

// Explicit property-wrapper type for both Xcode and command-line Swift toolchains.
private typealias HoverState = SwiftUI.State<Bool>

private enum Style {
    static let base = Color(red: 0.054, green: 0.059, blue: 0.070)
    static let rail = Color(red: 0.075, green: 0.080, blue: 0.094)
    static let panel = Color(red: 0.100, green: 0.105, blue: 0.120)
    static let inset = Color(red: 0.064, green: 0.068, blue: 0.081)
    static let line = Color.white.opacity(0.092)
    static let text = Color(red: 0.966, green: 0.958, blue: 0.928)
    static let soft = Color(red: 0.75, green: 0.753, blue: 0.778)
    static let muted = Color(red: 0.61, green: 0.62, blue: 0.66)
    static let gold = Color(red: 0.960, green: 0.808, blue: 0.548)
    static let amber = Color(red: 0.808, green: 0.603, blue: 0.328)
    static let mint = Color(red: 0.46, green: 0.83, blue: 0.69)
    static let rose = Color(red: 1, green: 0.59, blue: 0.56)
    static let foil = LinearGradient(colors: [Color(red: 1, green: 0.88, blue: 0.67), gold, amber],
                                    startPoint: .topLeading, endPoint: .bottomTrailing)
}

private extension View {
    func surface(_ color: Color = Style.panel, radius: CGFloat = 16, stroke: Color = Style.line) -> some View {
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        return background(shape.fill(color)).overlay(shape.strokeBorder(stroke).allowsHitTesting(false))
    }
    func toolButton(_ selected: Bool = false, radius: CGFloat = 9, flat: Bool = false) -> some View {
        buttonStyle(StudioButtonStyle(selected: selected, radius: radius, flat: flat))
            .accessibilityAddTraits(selected ? .isSelected : [])
    }
    func captionStyle() -> some View {
        font(.system(size: 10.5, weight: .semibold)).tracking(1.15).foregroundStyle(Style.muted)
    }
}

private struct StudioButtonStyle: ButtonStyle {
    let selected: Bool
    let radius: CGFloat
    let flat: Bool
    @HoverState private var hovering = false
    func makeBody(configuration: Configuration) -> some View {
        let fill = selected ? Style.gold.opacity(0.10) : Color.white.opacity(flat ? 0 : 0.035)
        let edge = selected ? Style.gold.opacity(flat ? 0.19 : 0.68) : Color.white.opacity(flat ? 0 : 0.095)
        return configuration.label
            .foregroundStyle(selected ? Style.gold : Style.soft)
            .background(Color.white.opacity(configuration.isPressed ? 0.10 : hovering ? 0.055 : 0),
                        in: RoundedRectangle(cornerRadius: radius))
            .surface(fill, radius: radius, stroke: edge)
            .contentShape(Rectangle())
            .onHover { hovering = $0 }
            .animation(.easeOut(duration: 0.12), value: hovering)
    }
}

private struct MainButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) var enabled
    @HoverState private var hovering = false
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 14, weight: .semibold))
            .foregroundStyle(Color(red: 0.12, green: 0.088, blue: 0.052))
            .padding(.horizontal, 14).frame(maxWidth: .infinity, minHeight: 45)
            .background(Style.foil, in: RoundedRectangle(cornerRadius: 11, style: .continuous))
            .brightness(enabled && hovering ? 0.06 : 0)
            .saturation(enabled ? 1 : 0.55)
            .opacity(enabled ? (configuration.isPressed ? 0.82 : 1) : 0.62)
            .shadow(color: Style.amber.opacity(enabled ? 0.13 : 0), radius: 10, y: 4)
            .contentShape(Rectangle()).onHover { hovering = $0 }
    }
}

private struct Choice: View {
    let title: String
    var detail: String? = nil
    var icon: String? = nil
    var compact = false
    let active: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 8) {
                if let icon {
                    Image(systemName: icon).font(.system(size: detail == nil ? 14 : 16, weight: .medium))
                        .frame(width: 18)
                }
                VStack(alignment: .leading, spacing: 3) {
                    Text(title).font(.system(size: 12.5, weight: .semibold))
                        .foregroundStyle(active ? Style.gold : Style.text)
                    if let detail {
                        Text(detail).font(.system(size: 11.5)).foregroundStyle(active ? Style.soft : Style.muted)
                    }
                }
                .lineLimit(1).minimumScaleFactor(0.88)
                if detail != nil && !compact {
                    Spacer(minLength: 0)
                    if active {
                        Image(systemName: "checkmark.circle.fill").font(.system(size: 12))
                    }
                }
            }
            .padding(.horizontal, detail == nil || compact ? 6 : 11)
            .frame(maxWidth: .infinity, minHeight: detail == nil ? 39 : 56)
        }.toolButton(active, radius: 10)
    }
}

private struct StudioTextBox: View {
    @Binding var text: String
    let placeholder: String
    var height: CGFloat = 106
    @FocusState private var focused: Bool

    var body: some View {
        ZStack(alignment: .topLeading) {
            if text.isEmpty {
                Text(placeholder).font(.system(size: 13.5)).foregroundStyle(Style.muted)
                    .padding(.horizontal, 13).padding(.vertical, 12).allowsHitTesting(false)
            }
            TextEditor(text: $text).scrollContentBackground(.hidden)
                .font(.system(size: 13.5)).lineSpacing(3).focused($focused)
                .foregroundStyle(Style.text).padding(.horizontal, 8).padding(.vertical, 10)
        }
        .frame(height: height)
        .surface(Style.inset, radius: 11, stroke: focused ? Style.gold.opacity(0.82) : .white.opacity(0.14))
    }
}

private struct Heading: View {
    let title: String
    let icon: String
    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: icon).foregroundStyle(Style.gold).font(.system(size: 14, weight: .medium))
            Text(title).font(.system(size: 14, weight: .semibold)).foregroundStyle(Style.text)
        }
    }
}

// MARK: - Navigation

private struct Brand: View {
    var body: some View {
        HStack(spacing: 10) {
            // A folded film strip forming the R monogram.
            ZStack {
                Path { p in
                    p.move(to: .init(x: 1, y: 31))
                    p.addLine(to: .init(x: 8, y: 14))
                    p.addLine(to: .init(x: 15, y: 14))
                    p.addLine(to: .init(x: 8, y: 31))
                    p.closeSubpath()
                    p.move(to: .init(x: 3, y: 9))
                    p.addLine(to: .init(x: 6, y: 2))
                    p.addLine(to: .init(x: 24, y: 2))
                    p.addCurve(to: .init(x: 21, y: 20), control1: .init(x: 37, y: 2), control2: .init(x: 35, y: 18))
                    p.addLine(to: .init(x: 14, y: 20))
                    p.addLine(to: .init(x: 17, y: 14))
                    p.addLine(to: .init(x: 22, y: 14))
                    p.addCurve(to: .init(x: 23, y: 9), control1: .init(x: 26, y: 14), control2: .init(x: 28, y: 9))
                    p.closeSubpath()
                }.fill(Style.foil)
                Path { p in
                    p.addLines([.init(x: 14, y: 20), .init(x: 23, y: 19), .init(x: 30, y: 31), .init(x: 21, y: 31)])
                    p.closeSubpath()
                }.fill(LinearGradient(colors: [Style.amber, Style.gold], startPoint: .top, endPoint: .bottom))
            }.frame(width: 34, height: 33).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 1) {
                Text("RIXSUN").font(.system(size: 17, weight: .heavy)).tracking(2.1)
                Text("AI STUDIO").font(.system(size: 9.5, weight: .semibold)).tracking(2.3).foregroundStyle(Style.gold)
            }
        }
    }
}

private struct Sidebar: View {
    @EnvironmentObject var s: Studio
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private func item(_ tool: Alat) -> some View {
        let active = s.alat == tool
        return Button {
            withAnimation(reduceMotion ? nil : .easeOut(duration: 0.15)) {
                s.alat = tool
                if tool == .galeri { s.muatSemuaProyek() }
            }
        } label: {
            HStack(spacing: 9) {
                Image(systemName: tool.ikon).font(.system(size: 15, weight: .medium)).frame(width: 19)
                Text(tool.judul).font(.system(size: 13.5, weight: active ? .semibold : .medium))
                    .lineLimit(1).minimumScaleFactor(0.88)
                    .frame(maxWidth: .infinity, alignment: .leading)
                if s.sedangJalan && s.alatJalan == tool {
                    Circle().fill(Style.mint).frame(width: 7, height: 7)
                        .accessibilityLabel(T("Berjalan", "In progress"))
                } else if tool == .galeri && !s.semuaProyek.isEmpty {
                    Text("\(s.semuaProyek.count)").font(.system(size: 11, weight: .medium)).monospacedDigit()
                }
            }
            .padding(.horizontal, 10).frame(height: 39)
        }.toolButton(active, flat: true).help(tool.judulPanjang)
    }

    private func group(_ title: String, _ tools: [Alat]) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title).captionStyle().padding(.leading, 12).padding(.bottom, 6)
            ForEach(tools) { tool in item(tool) }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Brand().padding(.leading, 9).frame(height: 76)
            VStack(alignment: .leading, spacing: 23) {
                group(T("PRODUKSI", "PRODUCTION"), [.film, .series, .reverse, .konten])
                group(T("VISUAL", "VISUALS"), [.gambar, .video, .perbesar])
                group(T("PUSTAKA", "LIBRARY"), [.galeri])
            }.padding(.top, 13)
            Spacer(minLength: 14)
            Rectangle().fill(Style.line).frame(height: 1).padding(.horizontal, 8).padding(.bottom, 11)
            item(.dukung)
            item(.pengaturan)
        }
        .padding(.horizontal, 12).padding(.bottom, 19)
        .background(Style.rail.ignoresSafeArea())
        .overlay(alignment: .trailing) { Rectangle().fill(Style.line).frame(width: 1).ignoresSafeArea() }
    }
}

private struct Toolbar: View {
    @EnvironmentObject var s: Studio
    var body: some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 5) {
                Text(s.alat.judulPanjang).font(.system(size: 24, weight: .semibold))
                    .tracking(-0.5).lineLimit(1).minimumScaleFactor(0.85)
                Text(s.alat.sub).font(.system(size: 13)).foregroundStyle(Style.muted).lineLimit(2)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 8)
            Button { s.alat = .otak } label: {
                HStack(spacing: 8) {
                    Image(systemName: "cpu").foregroundStyle(Style.gold).font(.system(size: 14))
                    Text(s.otakAktif.nama).font(.system(size: 12.5, weight: .medium))
                    Image(systemName: "chevron.right").font(.system(size: 10, weight: .semibold))
                }.padding(.horizontal, 12).frame(height: 34)
            }.toolButton(s.alat == .otak).help(Alat.otak.judulPanjang).fixedSize()
            Button { s.bahasa = (s.bahasa == "id") ? "en" : "id" } label: {
                HStack(spacing: 6) {
                    Image(systemName: "globe").font(.system(size: 14))
                    Text(s.bahasa.uppercased()).font(.system(size: 12, weight: .semibold))
                }.padding(.horizontal, 10).frame(height: 34)
            }.toolButton().help(T("Ganti bahasa ke Inggris", "Switch to Indonesian")).fixedSize()
        }.frame(height: 79)
    }
}

// MARK: - Original artwork for the empty preview

/// One fixed, cached illustration. It never reads or generates project media.
private enum Panorama {
    static let image: CGImage = {
        let w = 1600, h = 1000
        let space = CGColorSpace(name: CGColorSpace.sRGB)!
        let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                            space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        ctx.translateBy(x: 0, y: CGFloat(h))
        ctx.scaleBy(x: 1, y: -1)
        func ink(_ rgb: Int, _ alpha: CGFloat = 1) -> CGColor {
            CGColor(srgbRed: CGFloat(rgb >> 16) / 255, green: CGFloat((rgb >> 8) & 255) / 255,
                    blue: CGFloat(rgb & 255) / 255, alpha: alpha)
        }
        var seed: UInt64 = 737
        func random() -> CGFloat {
            seed = seed &* 6364136223846793005 &+ 1442695040888963407
            return CGFloat(seed >> 40) / 16777216
        }
        func fade(_ colors: [CGColor], _ y: CGFloat, _ end: CGFloat) {
            let gradient = CGGradient(colorsSpace: space, colors: colors as CFArray, locations: nil)!
            ctx.drawLinearGradient(gradient, start: CGPoint(x: 0, y: y), end: CGPoint(x: 0, y: end),
                                   options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
        }
        func glow(_ center: CGPoint, _ radius: CGFloat, _ colors: [CGColor]) {
            let gradient = CGGradient(colorsSpace: space, colors: colors as CFArray, locations: nil)!
            ctx.drawRadialGradient(gradient, startCenter: center, startRadius: 0, endCenter: center,
                                   endRadius: radius, options: [])
        }
        func polygon(_ points: [CGPoint], _ color: CGColor) {
            ctx.addLines(between: points)
            ctx.closePath()
            ctx.setFillColor(color)
            ctx.fillPath()
        }
        fade([ink(0x182630), ink(0x806953), ink(0xffcb86), ink(0xe5a469)], -40, 680)
        let sun = CGPoint(x: 977, y: 344)
        glow(sun, 740, [ink(0xffeaaf), ink(0xffb753, 0.53), ink(0xff9251, 0)])
        for _ in 0..<180 {
            let x = random() * 1600, y = random() * 375
            ctx.setFillColor(ink(0xffe8ba, random() * 0.6))
            ctx.fillEllipse(in: CGRect(x: x, y: y, width: 2, height: 2))
        }
        ctx.setFillColor(ink(0xfff4cc))
        ctx.fillEllipse(in: CGRect(x: sun.x - 83, y: sun.y - 83, width: 166, height: 166))
        // Wind-swept haze in the sky and between the ridgelines.
        func mist(_ y: CGFloat, _ color: Int, _ count: Int) {
            ctx.saveGState()
            ctx.scaleBy(x: 1, y: 0.08)
            for _ in 0..<count {
                let center = CGPoint(x: random() * 1600, y: (y + (random() - 0.5) * 130) / 0.08)
                glow(center, random() * 264 + 40, [ink(color, random() * 0.22), ink(color, 0)])
            }
            ctx.restoreGState()
        }
        mist(312, 0xffe2a2, 96)
        func pine(_ x: CGFloat, _ y: CGFloat, _ size: CGFloat, _ color: CGColor) {
            let top = y - size, lean = (random() - 0.5) * 0.22
            var points = [CGPoint(x: x, y: y + 5)]
            for side: CGFloat in [-1, 1] {
                for i in 0...12 {
                    let z = CGFloat(side < 0 ? 12 - i : i) / 12
                    let spread = (0.02 + 0.16 * z) * (0.5 + random() * 0.65)
                    let mid = x + (1 - z) * size * lean
                    points.append(CGPoint(x: mid + side * spread * size, y: top + size * z))
                    points.append(CGPoint(x: mid + side * spread * size * 0.34, y: top + size * (z - 0.08)))
                }
            }
            polygon(points, color)
        }
        func ridge(_ profile: [CGFloat], _ high: Int, _ low: Int, _ base: CGFloat,
                   roughness: CGFloat = 1, trees: CGFloat = 0) {
            var heights = [CGFloat](repeating: 0, count: w + 1)
            for x in 0..<w {
                let t = CGFloat(x) * CGFloat(profile.count - 1) / CGFloat(w)
                let k = Int(t)
                heights[x] = profile[k] + (profile[k+1] - profile[k]) * (t - CGFloat(k))
            }
            for span in [128, 64, 32, 16, 8, 4, 2] {
                var a = random() - 0.5
                for start in stride(from: 0, to: w, by: span) {
                    let b = random() - 0.5
                    for x in start..<min(w, start + span) {
                        let v = a + (b - a) * CGFloat(x - start) / CGFloat(span)
                        heights[x] += v * sqrt(CGFloat(span)) * 4.5 * roughness
                    }
                    a = b
                }
            }
            heights[w] = heights[w - 1]
            let ridgeLine = heights.indices.map { CGPoint(x: CGFloat($0), y: heights[$0]) }
            ctx.saveGState()
            ctx.addLines(between: ridgeLine + [CGPoint(x: w, y: h), CGPoint(x: 0, y: h)])
            ctx.closePath()
            ctx.clip()
            fade([ink(high), ink(low)], profile.min()! + 10, base)
            ctx.restoreGState()
            if trees > 0 {
                for x in stride(from: 0, to: w, by: 3) {
                    pine(CGFloat(x), heights[x] + trees * 0.18, trees * (0.35 + random()), ink(high))
                }
            }
        }
        ridge([310, 398, 355, 410, 326, 392, 442, 368, 425, 461, 417, 465, 395, 337, 386, 371, 298],
              0xac7651, 0xffcf8d, 530)
        ridge([390, 362, 316, 254, 307, 371, 405, 422, 454, 492, 506, 452, 425, 440, 369, 320, 298],
              0x674e41, 0xf6bc7d, 570, roughness: 0.8)
        glow(sun, 480, [ink(0xffda80, 0.39), ink(0xffb349, 0)])
        mist(476, 0xffcf88, 95)
        ridge([377, 411, 495, 453, 474, 519, 532, 591, 531, 538, 481, 508, 444, 394, 409, 381, 334],
              0x51413a, 0xefb77b, 660, trees: 9)
        mist(578, 0xffd08c, 100)
        ridge([380, 401, 447, 525, 561, 575, 658, 661, 635, 661, 566, 616, 554, 532, 504, 469, 443],
              0x293138, 0xbe895c, 748, trees: 22)
        mist(650, 0xffcc8d, 58)
        // A stepped temple on the near headland.
        let shadow = ink(0x171e22)
        func meru(_ x: CGFloat, _ y: CGFloat, _ size: CGFloat, _ levels: Int) {
            ctx.saveGState()
            ctx.translateBy(x: x, y: y)
            ctx.scaleBy(x: size, y: size)
            ctx.setFillColor(shadow)
            ctx.fill(CGRect(x: -30, y: -76, width: 60, height: 82))
            ctx.fill(CGRect(x: -48, y: -37, width: 96, height: 42))
            for i in 0..<levels {
                let radius = 65 - CGFloat(i) * 6
                let top = -74 - CGFloat(i) * 21
                let roof = CGMutablePath()
                roof.move(to: CGPoint(x: 0, y: top - 39))
                for d: CGFloat in [-1, 1] {
                    roof.addQuadCurve(to: .init(x: radius * d, y: top),
                                      control: .init(x: d * radius * 0.54, y: top + 2))
                    roof.addLine(to: .init(x: 0, y: top + 5))
                    roof.addLine(to: .init(x: 0, y: top - 39))
                }
                ctx.addPath(roof)
                ctx.fillPath()
            }
            let peak = -74 - CGFloat(levels) * 21
            polygon([.init(x: -5, y: peak), .init(x: 0, y: peak - 47), .init(x: 5, y: peak)], shadow)
            ctx.restoreGState()
        }
        ridge([605, 632, 667, 730, 766, 791, 790, 773, 731, 718, 651, 590, 569, 549, 579, 534, 513],
              0x171e22, 0x161b20, 800, roughness: 0.65, trees: 18)
        meru(1226, 585, 1, 7)
        meru(1121, 606, 0.62, 5)
        meru(1320, 579, 0.69, 5)
        for i in 0..<40 {
            let x = random() * 300
            pine(1370 + x, 580 - x * 0.21, 86 + random() * 106, shadow)
            pine(CGFloat(i) * 8, 685 + CGFloat(i) * 3, random() * 212 + 94, ink(0x10161c))
        }
        ridge([545, 660, 792, 851, 910, 820, 792, 708, 686, 631, 614],
              0x10161c, 0x0b0e12, 940, trees: 70)
        for (x, y, r): (CGFloat, CGFloat, CGFloat) in [(713, 333, 13), (758, 294, 19), (696, 276, 9), (821, 267, 11), (780, 345, 9)] {
            polygon([.init(x: x-r, y: y-r*0.32), .init(x: x, y: y), .init(x: x+r, y: y-r*0.58),
                     .init(x: x, y: y+r*0.24)], ink(0x352924))
        }
        let bytes = ctx.data!.assumingMemoryBound(to: UInt8.self)
        for p in stride(from: 0, to: h * w * 4, by: 4) {
            let grain = Int(random() * 12) - 6
            for c in 0..<3 { bytes[p+c] = UInt8(clamping: Int(bytes[p+c]) + grain) }
        }
        return ctx.makeImage()!
    }()
}

// MARK: - Local photo and video library

private extension URL {
    var studioVideo: Bool {
        ["mp4", "m4v", "mov", "mpg", "mpeg"].contains(pathExtension.lowercased())
    }
    var studioPhoto: Bool {
        let ext = pathExtension.lowercased()
        return ["jpg", "jpeg", "png", "heic", "heif", "webp", "avif", "tif", "tiff", "gif", "bmp"].contains(ext)
            || UTType(filenameExtension: ext)?.conforms(to: .image) == true
    }
}

private enum LibraryTab: Int, CaseIterable {
    case projects, photos, videos
    var label: String {
        switch self {
        case .projects: return T("Proyek", "Projects")
        case .photos: return T("Foto", "Photos")
        case .videos: return "Video" + (BAHASA == "en" ? "s" : "")
        }
    }
}

private final class MediaHub: ObservableObject {
    @Published var tab = LibraryTab.projects
    @Published var refresh = 0
    @Published var opened: [URL] = []

    func chooseMedia() {
        let picker = NSOpenPanel()
        picker.allowedContentTypes = [.image, .mpeg4Movie, .quickTimeMovie, .mpeg, UTType(filenameExtension: "m4v") ?? .movie]
        picker.allowsMultipleSelection = true
        picker.canChooseDirectories = false
        picker.prompt = T("Buka", "Open")
        if picker.runModal() == .OK {
            let files = picker.urls.filter { $0.studioVideo || $0.studioPhoto }
            if !files.isEmpty { opened = files; refresh += 1 }
        }
    }
    @Published var loading = false
    @Published private(set) var queue: [URL] = []
    @Published private(set) var index = 0
    @Published var expanded = false
    private weak var expandedWindow: NSWindow?
    func expand() {
        expanded = true
        if let window = NSApp.keyWindow, !window.styleMask.contains(.fullScreen) {
            expandedWindow = window
            window.toggleFullScreen(nil)
        }
    }
    func leaveFullScreen(_ window: NSWindow?) {
        guard expanded, window != nil, expandedWindow === window else { return }
        expandedWindow = nil
        close()
    }
    @Published var input: URL?
    let engine = Playback()
    var current: URL? { queue.indices.contains(index) ? queue[index] : nil }

    func select(_ i: Int) {
        guard queue.indices.contains(i) else { return }
        index = i
        if queue[i].studioVideo { engine.load(queue[i]) }
        else { engine.stop() }
    }
    func reset() {
        close()
        engine.stop()
        queue = []
        index = 0
        loading = false
    }
    func close() {
        if let window = expandedWindow, window.styleMask.contains(.fullScreen) {
            expandedWindow = nil
            window.toggleFullScreen(nil)
        }
        expandedWindow = nil
        if input != nil { input = nil }
        if expanded { expanded = false }
    }
    func inspect(_ url: URL) {
        engine.pause()
        input = url
        expand()
    }

    // Read-only enumeration includes nested Part_XX and adegan directories.
    static func scan(_ folder: URL, tab: LibraryTab) -> [URL] {
        let keys: Set<URLResourceKey> = [.isRegularFileKey, .isSymbolicLinkKey, .contentModificationDateKey]
        guard let entries = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: Array(keys),
                        options: [.skipsHiddenFiles, .skipsPackageDescendants]) else { return [] }
        var files = [(URL, Date)]()
        for case let file as URL in entries {
            if Task.isCancelled { return [] }
            guard (file.studioVideo && tab != .photos) || (file.studioPhoto && tab != .videos),
                  let info = try? file.resourceValues(forKeys: keys), info.isRegularFile == true,
                  info.isSymbolicLink != true else { continue }
            files.append((file, info.contentModificationDate ?? .distantPast))
        }
        return files.sorted {
            if tab != .projects && $0.1 != $1.1 { return $0.1 > $1.1 }
            if $0.0.studioVideo != $1.0.studioVideo { return $0.0.studioVideo }
            return $0.0.path.localizedStandardCompare($1.0.path) == .orderedAscending
        }.map(\.0)
    }

    @MainActor func present(folder: URL?, tab: LibraryTab, initial: [URL]) async {
        reset()
        if !initial.isEmpty { queue = initial; select(0) }
        guard let folder else { return }
        loading = true
        let worker = Task.detached(priority: .userInitiated) { Self.scan(folder, tab: tab) }
        let files = await withTaskCancellationHandler(operation: { await worker.value }, onCancel: { worker.cancel() })
        guard !Task.isCancelled else { return }
        let existing = Set(initial.map(\.path))
        queue = initial + files.filter { !existing.contains($0.path) }
        loading = false
        if initial.isEmpty && !queue.isEmpty { select(0) }
    }
}

private struct MediaThumb: View {
    let url: URL
    @StateObject private var image = PreviewImage()
    var body: some View {
        GeometryReader { geo in
            ZStack {
                Style.inset
                if let picture = image.bitmap {
                    Image(decorative: picture, scale: 1).resizable().scaledToFill()
                        .frame(width: geo.size.width, height: geo.size.height)
                } else if !url.studioVideo {
                    Image(systemName: "photo").foregroundStyle(Style.muted)
                }
                if url.studioVideo {
                    Image(systemName: "play.fill").font(.system(size: 10)).foregroundStyle(.white)
                        .frame(width: 26, height: 26).background(.black.opacity(0.72), in: Circle())
                }
            }.frame(width: geo.size.width, height: geo.size.height)
                .clipShape(RoundedRectangle(cornerRadius: 8))
        }
        .task(id: url) { await image.thumbnail(url) }
    }
}

// Serialize poster extraction when hardware thumbnails are unavailable.
private actor PosterRenderer {
    static let shared = PosterRenderer()
    func render(_ url: URL) -> CGImage? {
        guard !Task.isCancelled, let binary = FrameStream.executable else { return nil }
        let job = Process(), pipe = Pipe()
        job.executableURL = binary
        job.arguments = ["-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe", "-i", url.path,
                         "-frames:v", "1", "-an", "-vf", "scale=300:300:force_original_aspect_ratio=decrease",
                         "-threads", "1", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"]
        job.standardOutput = pipe
        job.standardError = FileHandle.nullDevice
        do { try job.run() } catch { return nil }
        let bytes = pipe.fileHandleForReading.readDataToEndOfFile()
        job.waitUntilExit()
        guard let src = CGImageSourceCreateWithData(bytes as CFData, nil) else { return nil }
        return CGImageSourceCreateImageAtIndex(src, 0, nil)
    }
}

private final class PreviewImage: ObservableObject {
    @Published var bitmap: CGImage?
    private static let cache: NSCache<NSURL, CGImage> = {
        let cache = NSCache<NSURL, CGImage>()
        cache.countLimit = 140
        return cache
    }()
    @MainActor func thumbnail(_ file: URL) async {
        bitmap = Self.cache.object(forKey: file as NSURL)
        guard bitmap == nil else { return }
        let worker = Task.detached(priority: .utility) { () -> CGImage? in
            if file.studioVideo {
                let generator = AVAssetImageGenerator(asset: AVURLAsset(url: file))
                generator.maximumSize = NSSize(width: 300, height: 300)
                generator.appliesPreferredTrackTransform = true
                if let image = try? await generator.image(at: .zero).image { return image }
                return await PosterRenderer.shared.render(file)
            }
            guard let src = CGImageSourceCreateWithURL(file as CFURL, nil) else { return nil }
            return CGImageSourceCreateThumbnailAtIndex(src, 0, [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceCreateThumbnailWithTransform: true,
                kCGImageSourceThumbnailMaxPixelSize: 300
            ] as CFDictionary)
        }
        let result = await withTaskCancellationHandler(operation: { await worker.value }, onCancel: { worker.cancel() })
        if !Task.isCancelled, let result {
            Self.cache.setObject(result, forKey: file as NSURL)
            bitmap = result
        }
    }
}

private struct IconControl: View {
    let name: String
    let title: String
    var primary = false
    let action: () -> Void
    var body: some View {
        Button(action: action) {
            Image(systemName: name).font(.system(size: primary ? 15 : 14, weight: .medium))
                .foregroundStyle(primary ? Style.base : Style.text).frame(width: primary ? 33 : 28, height: primary ? 33 : 28)
                .background(primary ? Style.gold : Color.clear, in: Circle())
        }.toolButton(radius: 18, flat: true).help(title).accessibilityLabel(title)
    }
}

private struct Transport: View {
    @EnvironmentObject var s: Studio
    @EnvironmentObject var hub: MediaHub
    @ObservedObject var engine: Playback
    private typealias SeekState = SwiftUI.State<Double?>
    @SeekState private var dragging: Double? = nil
    private func clock(_ value: Double) -> String {
        let t = Int(max(0, value))
        return String(format: "%02d:%02d", t / 60, t % 60)
    }
    private func toggle() {
        if engine.playing { engine.pause() }
        else { s.hentiAudio(); engine.play() }
    }
    var body: some View {
        VStack(spacing: 4) {
            HStack(spacing: 10) {
                Text(clock(dragging ?? engine.time))
                GeometryReader { geo in
                    let length = max(1, geo.size.width)
                    let position = max(0, min(1, (dragging ?? engine.time) / max(0.001, engine.duration)))
                    ZStack(alignment: .leading) {
                        Capsule().fill(.white.opacity(0.18)).frame(height: 4)
                        Capsule().fill(Style.gold).frame(width: length * position, height: 4)
                        Circle().fill(Style.gold).frame(width: 10, height: 10).offset(x: (length - 10) * position)
                    }.frame(maxHeight: .infinity).contentShape(Rectangle())
                        .gesture(DragGesture(minimumDistance: 0)
                            .onChanged { dragging = engine.duration * min(max(0, $0.location.x / length), 1) }
                            .onEnded { _ in
                                if let dragging { engine.seek(dragging) }
                                dragging = nil
                            })
                }.frame(height: 17)
                    .accessibilityLabel(T("Posisi video", "Video position"))
                    .accessibilityValue(clock(engine.time))
                    .accessibilityAdjustableAction { direction in engine.seek(engine.time + (direction == .increment ? 5 : -5)) }
                Text(clock(engine.duration)).foregroundStyle(Style.soft)
            }.font(.system(size: 11.5, weight: .medium, design: .monospaced))
            HStack(spacing: 6) {
                IconControl(name: "gobackward.5", title: T("Mundur 5 detik", "Back 5 seconds")) { engine.seek(engine.time - 5) }
                IconControl(name: engine.playing ? "pause.fill" : "play.fill",
                            title: engine.playing ? T("Jeda", "Pause") : T("Putar", "Play"), primary: true, action: toggle)
                IconControl(name: "goforward.5", title: T("Maju 5 detik", "Forward 5 seconds")) { engine.seek(engine.time + 5) }
                Spacer(minLength: 2)
                IconControl(name: engine.muted || engine.level == 0 ? "speaker.slash.fill" : "speaker.wave.2.fill",
                            title: T("Suara aktif atau nonaktif", "Toggle sound")) {
                    if engine.level == 0 { engine.level = 0.85; engine.muted = false } else { engine.muted.toggle() }
                }
                GeometryReader { geo in
                    let fraction = engine.muted ? 0 : engine.level
                    ZStack(alignment: .leading) {
                        Capsule().fill(.white.opacity(0.18)).frame(height: 4)
                        Capsule().fill(Style.gold).frame(width: geo.size.width * fraction, height: 4)
                        Circle().fill(Style.gold).frame(width: 9, height: 9)
                            .offset(x: (geo.size.width - 9) * fraction)
                    }.frame(maxHeight: .infinity).contentShape(Rectangle())
                        .gesture(DragGesture(minimumDistance: 0).onChanged { event in
                            engine.muted = false
                            engine.level = min(1, max(0, event.location.x / max(1, geo.size.width)))
                        })
                }.frame(width: 74, height: 24).accessibilityLabel("Volume")
                    .accessibilityValue("\(Int((engine.muted ? 0 : engine.level) * 100))%")
                    .accessibilityAdjustableAction { direction in
                        engine.muted = false
                        engine.level = min(1, max(0, engine.level + (direction == .increment ? 0.1 : -0.1)))
                    }
                Spacer(minLength: 2)
                IconControl(name: hub.expanded ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right",
                            title: hub.expanded ? T("Perkecil", "Exit full screen") : T("Layar penuh", "Full screen")) {
                    if hub.expanded { hub.close() } else { hub.expand() }
                }
            }
        }
        .padding(.horizontal, 10).padding(.vertical, 6)
        .surface(Style.inset, radius: 11)
        .onKeyPress(.space) { toggle(); return .handled }
    }
}

private struct MovieCanvas: View {
    @EnvironmentObject var s: Studio
    @ObservedObject var engine: Playback
    var body: some View {
        VStack(spacing: 6) {
            ZStack {
                Color.black
                if engine.failed {
                    Label(T("Video tidak dapat diputar.", "Unable to play video."), systemImage: "exclamationmark.triangle")
                        .font(.system(size: 13)).foregroundStyle(Style.soft)
                } else if engine.software {
                    if let frame = engine.frame {
                        Image(nsImage: frame).resizable().scaledToFit()
                    } else { ProgressView().controlSize(.small) }
                } else {
                    MovieSurface(player: engine.player)
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 10))
            .contentShape(Rectangle())
            .onTapGesture {
                if engine.playing { engine.pause() }
                else { s.hentiAudio(); engine.play() }
            }
            Transport(engine: engine)
        }
    }
}

private struct PhotoCanvas: View {
    @EnvironmentObject var hub: MediaHub
    let url: URL
    private typealias Zoom = SwiftUI.State<CGFloat>
    @Zoom private var scale: CGFloat = 1
    var body: some View {
        GeometryReader { geo in
            if let image = NSImage(contentsOf: url), image.size.width > 0, image.size.height > 0 {
                let fit = min(geo.size.width / image.size.width, geo.size.height / image.size.height)
                ScrollView([.horizontal, .vertical]) {
                    Image(nsImage: image).resizable().scaledToFit()
                        .frame(width: image.size.width * fit * scale, height: image.size.height * fit * scale)
                        .frame(minWidth: geo.size.width, minHeight: geo.size.height)
                        .contentShape(Rectangle())
                        .onTapGesture {
                            if !hub.expanded { hub.expand() }
                            else { scale = scale == 1 ? 2 : 1 }
                        }
                }.defaultScrollAnchor(.center)
            } else {
                Text(T("Foto tidak dapat dibuka.", "Unable to open photo."))
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .background(.black).clipShape(RoundedRectangle(cornerRadius: 11))
        .overlay(alignment: .bottomTrailing) {
            HStack(spacing: 4) {
                IconControl(name: "minus.magnifyingglass", title: T("Perkecil", "Zoom out")) { scale = max(1, scale - 0.5) }
                Text("\(Int(scale * 100))%").font(.system(size: 11, weight: .medium)).monospacedDigit()
                IconControl(name: "plus.magnifyingglass", title: T("Perbesar", "Zoom in")) { scale = min(5, scale + 0.5) }
                IconControl(name: hub.expanded ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right",
                            title: hub.expanded ? T("Kembali", "Back") : T("Layar penuh", "Full screen")) {
                    if hub.expanded { hub.close() } else { hub.expand() }
                }
            }.padding(3).surface(.black.opacity(0.78), radius: 10).padding(9)
        }
    }
}

private struct Viewer: View {
    @EnvironmentObject var hub: MediaHub
    @EnvironmentObject var s: Studio
    let wide: Bool
    private var showStrip: Bool {
        hub.input == nil && hub.queue.count > 1 && (wide || s.alat != .galeri || (hub.tab == .projects && hub.opened.isEmpty))
    }
    private func step(_ delta: Int) {
        guard hub.input == nil, !hub.queue.isEmpty else { return }
        s.hentiAudio()
        hub.select((hub.index + delta + hub.queue.count) % hub.queue.count)
    }

    var body: some View {
        if let url = hub.input ?? hub.current {
            VStack(spacing: wide ? 12 : 7) {
                HStack(spacing: 6) {
                    Text(url.lastPathComponent).font(.system(size: wide ? 15 : 12.5, weight: .medium))
                        .foregroundStyle(Style.soft).lineLimit(1).truncationMode(.middle).help(url.path)
                    Spacer(minLength: 0)
                    if hub.input == nil && hub.queue.count > 1 {
                        IconControl(name: "chevron.left", title: T("Sebelumnya", "Previous")) { step(-1) }
                        Text("\(hub.index + 1) / \(hub.queue.count)").monospacedDigit()
                            .font(.system(size: 11.5, weight: .medium)).foregroundStyle(Style.gold)
                        IconControl(name: "chevron.right", title: T("Berikutnya", "Next")) { step(1) }
                    }
                    if wide {
                        IconControl(name: "xmark", title: T("Tutup", "Close")) { hub.close() }
                            .keyboardShortcut(.cancelAction)
                    }
                }.frame(height: 28)
                HStack(spacing: 9) {
                    if url.studioVideo {
                        MovieCanvas(engine: hub.engine)
                    } else {
                        PhotoCanvas(url: url).id(url)
                    }
                    if showStrip {
                        ScrollViewReader { scroll in
                            ScrollView {
                                LazyVStack(spacing: 7) {
                                    ForEach(Array(hub.queue.enumerated()), id: \.element) { i, item in
                                        Button {
                                            s.hentiAudio()
                                            hub.select(i)
                                        } label: {
                                            MediaThumb(url: item).frame(height: wide ? 78 : 62).padding(3)
                                        }.toolButton(hub.index == i, radius: 10).id(i).help(item.lastPathComponent)
                                    }
                                }
                            }
                            .onChange(of: hub.index, initial: true) { _, next in scroll.scrollTo(next, anchor: .center) }
                        }.frame(width: wide ? 100 : 66)
                    }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .onKeyPress(.leftArrow) { step(-1); return .handled }
            .onKeyPress(.rightArrow) { step(1); return .handled }
        }
    }
}

private struct LibraryGrid: View {
    @EnvironmentObject var hub: MediaHub
    @EnvironmentObject var s: Studio
    var body: some View {
        if hub.loading {
            ProgressView().controlSize(.small).frame(maxWidth: .infinity)
        } else if hub.queue.isEmpty {
            Text(T("Belum ada media di folder hasil.", "No media in the output folder.")).foregroundStyle(Style.soft)
        } else {
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 122), spacing: 10)], spacing: 10) {
                ForEach(Array(hub.queue.enumerated()), id: \.element) { i, url in
                    Button {
                        s.hentiAudio()
                        hub.select(i)
                    } label: {
                        VStack(alignment: .leading, spacing: 6) {
                            MediaThumb(url: url).frame(height: 99)
                            Text(url.lastPathComponent).font(.system(size: 12, weight: .medium))
                                .lineLimit(1).truncationMode(.middle)
                            Text(url.deletingLastPathComponent().lastPathComponent).font(.system(size: 11))
                                .foregroundStyle(Style.muted).lineLimit(1)
                        }.padding(8)
                    }.toolButton(i == hub.index, radius: 10).help(url.path)
                }
            }
        }
    }
}

// MARK: - Preview, progress and dialogue

private struct Matte: View {
    var body: some View {
        GeometryReader { geo in
            Image(decorative: Panorama.image, scale: 1)
                .resizable().scaledToFill().frame(width: geo.size.width, height: geo.size.height)
                .clipped()
        }.allowsHitTesting(false)
    }
}

private struct IdlePreview: View {

    @EnvironmentObject var s: Studio
    let tool: Alat
    private var title: String {
        switch tool {
        case .film, .series, .konten: return T("Mulai dari sebuah ide", "Start with an idea")
        case .reverse: return T("Cerita baru", "A new story")
        case .gambar: return T("Dari teks ke gambar", "From text to image")
        case .video: return T("Hidupkan gambar", "Bring an image to life")
        case .perbesar: return T("Perbesar gambar", "Upscale images")
        default: return T("Galeri studio", "Studio gallery")
        }
    }
    private var configured: Bool {
        let input: String
        switch tool {
        case .film: input = s.fCerita
        case .konten: input = s.topik
        case .series: input = s.sSumber
        case .reverse: input = s.rLink
        case .gambar: input = s.gTeks
        case .video: return s.vGambar != nil && !s.vTeks.trimmingCharacters(in: .whitespaces).isEmpty
        case .perbesar: return !s.files.isEmpty
        default: return false
        }
        return !input.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }
    private var hint: String {
        switch tool {
        case .film: return T("Pilih ide cepat atau tulis premis untuk memulai.", "Choose a preset or write a premise to begin.")
        case .series: return T("Masukkan cerita atau pilih berkas sumber.", "Enter a story or choose a source file.")
        case .reverse: return T("Tempel tautan video YouTube untuk memulai.", "Paste a YouTube video link to begin.")
        case .konten: return T("Pilih ide cepat atau masukkan topik Shorts.", "Choose a preset or enter a Shorts topic.")
        case .gambar: return T("Jelaskan gambar yang ingin Anda buat.", "Describe the image you want to create.")
        case .video: return T("Pilih gambar dan jelaskan gerakannya.", "Choose a source image and describe the motion.")
        case .perbesar: return T("Pilih gambar untuk diperbesar.", "Choose images to upscale.")
        default: return T("Pilih proyek di galeri untuk melihat hasilnya.", "Choose a project in the gallery to preview it.")
        }
    }

    var body: some View {
        ZStack(alignment: .bottom) {
            Matte()
            LinearGradient(stops: [.init(color: .black.opacity(0.13), location: 0),
                                   .init(color: .clear, location: 0.46),
                                   .init(color: .black.opacity(0.65), location: 1)],
                           startPoint: .top, endPoint: .bottom)
            Canvas { ctx, size in
                for x in [CGFloat(0), size.width] {
                    for y in [CGFloat(0), size.height] {
                        var line = Path()
                        line.move(to: .init(x: x == 0 ? 17 : x - 17, y: y))
                        line.addLine(to: .init(x: x, y: y))
                        line.addLine(to: .init(x: x, y: y == 0 ? 17 : y - 17))
                        ctx.stroke(line, with: .color(.white.opacity(0.65)), lineWidth: 2)
                    }
                }
            }.padding(16)
            VStack(spacing: 6) {
                Text(configured ? T("Siap diproduksi", "Ready for production") : title)
                    .font(.system(size: 18, weight: .semibold)).tracking(-0.25)
                Text(configured ? T("Periksa pengaturan sebelum memulai produksi.", "Check your settings before starting production.") : hint).font(.system(size: 13)).foregroundStyle(.white.opacity(0.84))
            }
            .multilineTextAlignment(.center).shadow(color: .black, radius: 5)
            .padding(.horizontal, 28).padding(.bottom, 37)
        }
    }
}

private struct Production: View {
    @EnvironmentObject var s: Studio
    private var steps: [(String, String)] { [
        ("text.quote", T("Dialog", "Script")), ("waveform", T("Suara", "Voice")),
        ("photo", T("Gambar", "Images")), ("film", "Video"), ("sparkles", T("Rakit", "Build"))
    ] }

    var body: some View {
        VStack(spacing: 14) {
            HStack {
                if let tool = s.alatJalan {
                    Label(tool.judul, systemImage: tool.ikon).font(.system(size: 13, weight: .semibold))
                }
                Spacer()
                if let mulai = s.waktuMulai {
                    TimelineView(.periodic(from: mulai, by: 1)) { ctx in
                        let diff = Int(ctx.date.timeIntervalSince(mulai))
                        Label(String(format: "%02d:%02d", diff / 60, diff % 60), systemImage: "timer")
                            .font(.system(size: 12, weight: .medium, design: .monospaced))
                    }
                }
            }.foregroundStyle(Style.soft)
            Spacer(minLength: 0)
            if !s.seriesPartStatus.isEmpty {
                Text(s.seriesPartStatus).font(.system(size: 12, weight: .medium))
                    .foregroundStyle(Style.gold).lineLimit(2).help(s.seriesPartStatus)
            }
            HStack(alignment: .lastTextBaseline, spacing: 12) {
                Text(s.tahapLabel).font(.system(size: 17, weight: .semibold)).lineLimit(3)
                Spacer(minLength: 0)
                Text("\(Int(s.progres * 100))%").font(.system(size: 25, weight: .medium))
                    .monospacedDigit().foregroundStyle(Style.gold)
            }
            GeometryReader { geo in
                Capsule().fill(.white.opacity(0.13)).overlay(alignment: .leading) {
                    Capsule().fill(Style.foil).frame(width: geo.size.width * min(max(s.progres, 0), 1))
                        .animation(.easeOut(duration: 0.3), value: s.progres)
                }
            }.frame(height: 6)
            if s.tahapTotal == 5 {
                HStack(spacing: 2) {
                    ForEach(0..<5, id: \.self) { i in
                        let active = i + 1 == s.tahapIndeks
                        let finished = i + 1 < s.tahapIndeks
                        VStack(spacing: 6) {
                            Image(systemName: finished ? "checkmark.circle.fill" : steps[i].0)
                                .font(.system(size: 15, weight: .medium)).frame(height: 20)
                            Text(steps[i].1).font(.system(size: 11.5, weight: active ? .semibold : .medium))
                        }
                        .foregroundStyle(finished ? Style.mint : active ? Style.gold : Style.soft)
                        .frame(maxWidth: .infinity)
                    }
                }.padding(.vertical, 4)
            }
            Text(s.logTerbaru.isEmpty ? T("Menyiapkan proses…", "Preparing…") : s.logTerbaru)
                .font(.system(size: 11.5, design: .monospaced)).foregroundStyle(Style.soft)
                .lineLimit(2).help(s.logTerbaru).frame(maxWidth: .infinity, alignment: .leading)
            Spacer(minLength: 0)
        }.padding(20)
            .background { Matte().opacity(0.10) }
            .background(Style.inset)
    }
}

private struct Dialogue: View {
    let script: NaskahLive?
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                Heading(title: T("Naskah & dialog", "Script & dialogue"), icon: "text.bubble")
                Spacer()
                if let script {
                    Text("\(script.adegan.count) " + T("adegan", "scenes"))
                        .font(.system(size: 12, weight: .medium)).foregroundStyle(Style.gold)
                }
            }.frame(height: 47).padding(.horizontal, 18)
            Rectangle().fill(Style.line).frame(height: 1)
            if let script {
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(script.adegan) { item in
                            let gender = item.gender.lowercased()
                            let female = gender.contains("perempuan") || gender.contains("wanita") || gender.contains("female")
                            HStack(alignment: .top, spacing: 12) {
                                Text(String(format: "%02d", item.id))
                                    .font(.system(size: 11, weight: .medium, design: .monospaced))
                                    .foregroundStyle(Style.muted).frame(width: 26, height: 22)
                                    .surface(Style.inset, radius: 5)
                                VStack(alignment: .leading, spacing: 5) {
                                    HStack(spacing: 9) {
                                        Text(item.tokoh).font(.system(size: 13, weight: .semibold))
                                            .foregroundStyle(female ? Style.gold : Style.mint)
                                        Text(female ? T("Suara wanita", "Female voice") : T("Suara pria", "Male voice"))
                                            .font(.system(size: 11)).foregroundStyle(Style.muted)
                                    }
                                    Text("“\(item.dialog)”").font(.system(size: 13.5)).lineSpacing(2)
                                        .textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                                }
                                Spacer(minLength: 0)
                            }.padding(.vertical, 13)
                            if item.id != script.adegan.last?.id {
                                Rectangle().fill(Style.line).frame(height: 1)
                            }
                        }
                    }.padding(.horizontal, 17)
                }.id(script.judul)
            } else {
                HStack(spacing: 15) {
                    Image(systemName: "waveform").font(.system(size: 21, weight: .medium))
                        .foregroundStyle(Style.gold).frame(width: 43, height: 43)
                        .surface(Style.gold.opacity(0.07), radius: 12, stroke: Style.gold.opacity(0.14))
                    Text(T("Dialog dan suara tiap karakter akan muncul di sini setelah naskah selesai ditulis.",
                           "Dialogue and voice assignments will appear here once the script is ready."))
                        .font(.system(size: 13)).lineSpacing(3).foregroundStyle(Style.soft)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                }.padding(18).frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }.surface()
    }
}

struct LiveStudioStage: View {
    @EnvironmentObject var s: Studio
    let height: CGFloat

    @EnvironmentObject private var hub: MediaHub
    private var tab: LibraryTab { s.alat == .galeri ? hub.tab : .projects }
    private var externalSelection: Bool { s.alat == .galeri && !hub.opened.isEmpty }
    private var request: String {
        [s.alat.rawValue, activeResult?.folder.path ?? "", activeResult?.id.uuidString ?? "",
         String(tab.rawValue), String(hub.refresh), String(s.sedangJalan)].joined(separator: "|")
    }

    var activeResult: HasilProyek? {
        if tab != .projects || externalSelection { return nil }
        if s.alat == .galeri { return s.proyekDipilihGaleri }
        return s.hasilTerakhir[s.alat] ?? s.semuaProyek.first(where: { $0.kategori == s.alat.rawValue })
    }

    var activeScript: NaskahLive? {
        if s.sedangJalan { return s.naskahBerjalan }
        return activeResult?.naskah
    }

    private var showDialogue: Bool {
        if activeScript != nil { return true }
        if s.sedangJalan { return s.tahapTotal == 5 }
        return [.film, .series, .reverse, .konten].contains(s.alat)
    }

    private var format: String {
        switch s.alat {
        case .film: return "9:16  ·  \(s.fDurasi) " + T("dtk", "sec")
        case .konten, .series, .reverse: return "9:16"
        case .gambar: return s.arah == "tegak" ? "9:16" : (s.arah == "mendatar" ? "16:9" : "1:1")
        case .video: return "\(s.detik) " + T("dtk", "sec")
        case .perbesar: return "2×"
        default: return ""
        }
    }

    private var header: some View {
        HStack(spacing: 8) {
            Heading(title: s.sedangJalan ? T("Produksi", "Production") : T("Pratinjau", "Preview"),
                    icon: s.sedangJalan ? "circle.dotted" : "play.rectangle")
            Spacer(minLength: 0)
            if s.sedangJalan {
                let series = s.alatJalan == .series
                Button { s.hentikanProses() } label: {
                    Label(series ? T("Jeda proses", "Pause series") : T("Batalkan", "Cancel"),
                          systemImage: series ? "pause.fill" : "xmark")
                        .foregroundStyle(series ? Style.gold : Style.rose)
                        .font(.system(size: 12, weight: .medium)).padding(.horizontal, 10).frame(height: 29)
                }.toolButton()
            } else if let res = activeResult {
                Button { NSWorkspace.shared.open(res.folder) } label: {
                    Label("Finder", systemImage: "folder").font(.system(size: 12, weight: .medium))
                        .padding(.horizontal, 9).frame(height: 29)
                }.toolButton()
                if let meta = res.metadataText, !meta.isEmpty {
                    Button { s.salin(meta, T("Caption disalin!", "Caption copied!")) } label: {
                        Label("Caption", systemImage: "doc.on.doc").font(.system(size: 12, weight: .medium))
                            .padding(.horizontal, 9).frame(height: 29)
                    }.toolButton().help(T("Salin caption", "Copy caption"))
                }
            } else if !format.isEmpty {
                Label(format, systemImage: "viewfinder")
                    .font(.system(size: 12, weight: .medium)).monospacedDigit()
                    .foregroundStyle(Style.soft).labelStyle(.titleAndIcon)
            }
        }.frame(height: 29)
    }

    var body: some View {
        VStack(spacing: 16) {
            VStack(alignment: .leading, spacing: 13) {
                header
                if s.sedangJalan {
                    Production().clipShape(RoundedRectangle(cornerRadius: 11))
                } else if !hub.expanded && (hub.current != nil || activeResult != nil || tab != .projects) {
                    if hub.current != nil {
                        Viewer(wide: false)
                    } else if hub.loading {
                        ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
                    } else {
                        VStack(spacing: 12) {
                            Image(systemName: "photo.on.rectangle.angled").font(.system(size: 26)).foregroundStyle(Style.gold)
                            Text(T("Belum ada media yang bisa ditampilkan.", "No media to display yet."))
                                .foregroundStyle(Style.soft)
                        }.frame(maxWidth: .infinity, maxHeight: .infinity).surface(Style.inset, radius: 10)
                    }
                    if let audio = activeResult?.audioURL {
                        Button {
                            hub.engine.pause()
                            s.toggleAudio(audio)
                        } label: {
                            HStack(spacing: 9) {
                                Image(systemName: s.audioSedangMain ? "stop.circle.fill" : "play.circle.fill")
                                    .font(.system(size: 18)).foregroundStyle(Style.gold)
                                Text(s.audioSedangMain ? T("Hentikan audio", "Stop audio") : T("Putar audio dialog", "Play dialogue audio"))
                                    .font(.system(size: 12.5, weight: .medium))
                                Spacer()
                                Text("WAV").captionStyle()
                            }.padding(.horizontal, 10).frame(height: 35)
                        }.toolButton()
                    }
                } else if hub.expanded {
                    Color.clear
                } else {
                    IdlePreview(tool: s.alat)
                        .clipShape(RoundedRectangle(cornerRadius: 11))
                        .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(Style.line))
                }
            }
            .padding(16)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading).surface()
            if showDialogue {
                Dialogue(script: activeScript)
                    .frame(height: activeScript == nil ? min(178, max(142, height * 0.24)) : min(300, max(155, height * 0.30)))
            }
        }
        .task(id: request) {
            if s.sedangJalan { hub.reset(); return }
            if externalSelection {
                await hub.present(folder: nil, tab: .projects, initial: hub.opened)
                return
            }
            let result = activeResult
            let folder = tab == .projects ? result?.folder : URL(fileURLWithPath: HASIL, isDirectory: true)
            var initial = [URL]()
            if let video = result?.videoURL { initial.append(video) }
            initial.append(contentsOf: result?.gambarURLs ?? [])
            await hub.present(folder: folder, tab: tab, initial: initial)
        }
        .onDisappear { hub.reset() }
    }
}

// MARK: - Left Column Controls + Quick Prompt Presets

struct LeftControlDeck: View {
    @EnvironmentObject var s: Studio

    let filmPresets: [(String, String, String)] = [
        (T("Pocong Jawa", "Javanese Ghost"), "Malam Jumat Kliwon di kebun bambu Jawa, Sari (perempuan) panik mengajak Raka (laki-laki) pulang karena mencium bau kamboja dan melihat sosok pocong berdiri kaku di balik rumpun bambu.", "Two friends walking past a misty Javanese bamboo forest at night suddenly encounter a ghostly figure."),
        (T("Sumur Keraton", "Palace Well"), "Di dekat sumur batu tua malam hari, Ningsih (perempuan) memperingatkan Dimas (laki-laki) agar tidak menimba air tengah malam, namun ember terasa berat dan sesosok bayangan putih muncul di belakang mereka.", "At an ancient stone well at midnight, Ningsih warns Dimas not to draw water, right before a pale apparition appears."),
        (T("Warung Kopi", "Coffee Stall"), "Di warung kopi pinggir jalan saat hujan malam, Bima (laki-laki) menunjukkan peta harta karun tua kepada sahabatnya Tari (perempuan) yang curiga peta itu adalah jebakan.", "At a rainy night coffee stall, Bima shows an old treasure map to his skeptical friend Tari.")
    ]

    let shortsPresets: [(String, String, String)] = [
        (T("Sejarah HP", "Phone History"), "Sejarah evolusi telepon genggam dari bata berat tahun 1983 hingga smartphone modern", "History of mobile phones from 1983 brick phones to modern smartphones"),
        (T("Asal Kopi", "Coffee Origins"), "Legenda penemuan biji kopi pertama kali oleh penggembala kambing di Ethiopia", "Legend of how coffee beans were first discovered in Ethiopia"),
        (T("Langit Biru", "Blue Skies"), "Penjelasan ilmiah sederhana kenapa langit berwarna biru di siang hari dan jingga saat senja", "Simple science behind why the sky is blue during the day and orange at sunset")
    ]


    let height: CGFloat

    private var largeUtility: Bool {
        !s.sedangJalan && [.otak, .pengaturan, .dukung].contains(s.alat)
    }

    var body: some View {
        VStack(spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    switch s.alat {
                    case .film: filmDeck
                    case .series: seriesDeck
                    case .reverse: reverseDeck
                    case .konten: kontenDeck
                    case .gambar: gambarDeck
                    case .video: videoDeck
                    case .perbesar: perbesarDeck
                    case .galeri: galeriDeck
                    case .otak: otakDeck
                    case .pengaturan: pengaturanDeck
                    case .dukung: dukungDeck
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(20)
            }
            .id(s.alat)
            if ![.galeri, .otak, .pengaturan, .dukung].contains(s.alat) {
                Rectangle().fill(Style.line).frame(height: 1)
                startButton.padding(.horizontal, 20).padding(.vertical, 16)
            }
        }
        .surface()
    }

    @ViewBuilder private var startButton: some View {
        switch s.alat {
        case .film:
            actionButton(label: T("Produksi Film Dialog", "Produce Dialogue Film"), aktif: !s.fCerita.trimmingCharacters(in: .whitespaces).isEmpty) {
                s.jalankan(["film", "\(s.fDurasi)", s.fCepat ? "cepat" : "ai", s.fGaya, s.fCerita.trimmingCharacters(in: .whitespacesAndNewlines)])
            }
        case .series:
            tombolMulai(T("Produksi Series Film (\(s.sPart) Part)", "Produce Film Series (\(s.sPart) Parts)"), disabled: s.sSumber.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty) {
                s.jalankan(["series", "\(s.sPart)", s.sCepat ? "cepat" : "ai", s.sGaya, s.sSumber.trimmingCharacters(in: .whitespacesAndNewlines)])
            }
        case .reverse:
            tombolMulai(T("Reverse Engineer Film (1:1)", "Reverse Engineer Film (1:1)"), disabled: s.rLink.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty) {
                s.jalankan(["reverse", s.rCepat ? "cepat" : "ai", s.rGaya, s.rLink.trimmingCharacters(in: .whitespacesAndNewlines)])
            }
        case .konten:
            actionButton(label: T("Buat Konten Shorts", "Create Shorts"), aktif: !s.topik.trimmingCharacters(in: .whitespaces).isEmpty) {
                s.jalankan(["konten", s.cepat ? "cepat" : "ai", s.gayaVisual, s.topik.trimmingCharacters(in: .whitespacesAndNewlines)])
            }
        case .gambar:
            actionButton(label: T("Generate Gambar", "Generate Images"), aktif: !s.gTeks.trimmingCharacters(in: .whitespaces).isEmpty) {
                s.jalankan(["gambar", s.arah, "\(s.jumlah)", s.gTeks.trimmingCharacters(in: .whitespacesAndNewlines)])
            }
        case .video:
            actionButton(label: T("Render Video AI", "Render AI Video"), aktif: s.vGambar != nil && !s.vTeks.trimmingCharacters(in: .whitespaces).isEmpty) {
                if let g = s.vGambar { s.jalankan(["video", g.path, "\(s.detik)", s.vTeks.trimmingCharacters(in: .whitespacesAndNewlines)]) }
            }
        case .perbesar:
            actionButton(label: T("Perbesar 2× HD", "Upscale 2× HD"), aktif: !s.files.isEmpty) {
                s.jalankan(["perbesar"] + s.files.map(\.path))
            }
        default: EmptyView()
        }
    }

    func tombolMulai(_ label: String, disabled: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) { Label(label, systemImage: "sparkles") }
            .buttonStyle(MainButtonStyle()).disabled(disabled || s.sedangJalan)
    }

    func actionButton(label: String, aktif: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 9) {
                Image(systemName: s.sedangJalan ? "hourglass" : "sparkles")
                Text(s.sedangJalan ? T("Sedang Memproduksi…", "Producing…") : label)
                    .lineLimit(1).minimumScaleFactor(0.9)
                Spacer(minLength: 0)
                HStack(spacing: 3) {
                    Image(systemName: "command")
                    Image(systemName: "return")
                }
                .font(.system(size: 11, weight: .medium)).padding(.horizontal, 6).padding(.vertical, 4)
                .background(.black.opacity(0.09), in: RoundedRectangle(cornerRadius: 5)).accessibilityHidden(true)
            }
        }
        .buttonStyle(MainButtonStyle()).disabled(!aktif || s.sedangJalan)
        .keyboardShortcut(.return, modifiers: .command)
    }

    private func field<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 9) {
            Text(title).font(.system(size: 13.5, weight: .semibold)).foregroundStyle(Style.text)
            content()
        }
    }

    private func visualStyle(_ selection: Binding<String>) -> some View {
        field(T("Gaya visual", "Visual style")) {
            HStack(spacing: 8) {
                Choice(title: "2D", icon: "square.on.circle", active: selection.wrappedValue == "2d") { selection.wrappedValue = "2d" }
                Choice(title: "3D", icon: "cube", active: selection.wrappedValue == "3d") { selection.wrappedValue = "3d" }
                Choice(title: T("Realistis", "Realistic"), icon: "camera.aperture", active: selection.wrappedValue == "realistis") { selection.wrappedValue = "realistis" }
            }
        }
    }

    private func engine(_ selection: Binding<Bool>, seconds: Int? = nil) -> some View {
        let ai = seconds == 30 ? T("±1 jam", "~1 hr") : T("±2 jam", "~2 hrs")
        let zoom = seconds == 30 ? T("±15 menit", "~15 min") : T("±30 menit", "~30 min")
        return field(T("Mesin gerak", "Motion engine")) {
            HStack(spacing: 8) {
                Choice(title: "Video AI (LTX)", detail: seconds == nil ? nil : ai, icon: "video",
                       active: !selection.wrappedValue) { selection.wrappedValue = false }
                Choice(title: T("Cepat (Zoom)", "Fast (Zoom)"), detail: seconds == nil ? nil : zoom,
                       icon: "bolt", active: selection.wrappedValue) { selection.wrappedValue = true }
            }
        }
    }

    private func presets(_ items: [(String, String, String)], target: Binding<String>) -> some View {
        HStack(spacing: 6) {
            Image(systemName: "lightbulb").font(.system(size: 13)).foregroundStyle(Style.gold)
                .frame(width: 16).help(T("Ide cepat", "Quick presets"))
            ForEach(items, id: \.0) { preset in
                let value = s.bahasa == "en" ? preset.2 : preset.1
                Button { target.wrappedValue = value } label: {
                    Text(preset.0).font(.system(size: 11.5, weight: .medium))
                        .lineLimit(1).minimumScaleFactor(0.88)
                        .padding(.horizontal, 6).frame(maxWidth: .infinity, minHeight: 28)
                }.toolButton(target.wrappedValue == value, radius: 7).help(value)
            }
        }
    }

    var filmDeck: some View {
        Group {
            field(T("Premis cerita & karakter", "Story premise & characters")) {
                StudioTextBox(text: $s.fCerita,
                    placeholder: T("Tulis ide cerita dan tokohnya, atau pilih ide cepat di bawah…",
                                   "Describe your story and characters, or try a preset below…"),
                    height: min(225, max(92, height - 464)))
                presets(filmPresets, target: $s.fCerita)
            }
            field(T("Durasi & adegan", "Duration & scenes")) {
                HStack(spacing: 8) {
                    Choice(title: T("30 detik", "30 sec"), detail: T("4 adegan", "4 scenes"), icon: "clock", active: s.fDurasi == 30) { s.fDurasi = 30 }
                    Choice(title: T("55 detik", "55 sec"), detail: T("8 adegan", "8 scenes"), icon: "clock", active: s.fDurasi == 55) { s.fDurasi = 55 }
                }
            }
            visualStyle($s.fGaya)
            engine($s.fCepat, seconds: s.fDurasi)
        }
    }

    var kontenDeck: some View {
        Group {
            field(T("Topik Shorts", "Shorts topic")) {
                StudioTextBox(text: $s.topik, placeholder: T("Misalnya, mengapa langit tampak biru?", "Why does the sky look blue?"), height: min(240, max(120, height - 390)))
                presets(shortsPresets, target: $s.topik)
            }
            visualStyle($s.gayaVisual)
            engine($s.cepat, seconds: 55)
        }
    }

    var seriesDeck: some View {
        let seriesPresets: [(String, String)] = [
            (T("Keris Nagasasra (Mitologi Jawa)", "Nagasasra Kris (Javanese Myth)"),
             "Pewaris Keris Nagasasra di Balik Dapur Keraton: Seorang abdi dalem dapur keraton yang selalu dihina pangeran angkuh ternyata adalah putra mahkota sah pewaris Keris Nagasasra yang disembunyikan sejak kudeta istana."),
            (T("Perjanjian Pantai Selatan", "Southern Sea Pact"),
             "Perjanjian Tiga Malam di Pesisir Selatan: Demi menyelamatkan desanya dari wabah misterius, seorang pemuda menyetujui nikah kontrak gaib dengan utusan Pantai Selatan yang ternyata terikat dengan rahasia darah keluarganya."),
            (T("Tabib Istana Terbuang", "Exiled Palace Healer"),
             "Tabib Istana yang Terbuang: Putri bungsu keluarga tabib kuno yang dianggap tak berbakat ternyata satu-satunya yang mampu menyembuhkan kutukan penyakit misterius sang pewaris kerajaan.")
        ]
        return Group {
            field(T("Ide cerita, judul, atau tautan referensi", "Story idea, title or reference URL")) {
                StudioTextBox(text: $s.sSumber, placeholder: T("Masukkan premis atau pilih berkas…", "Enter a premise or choose a file…"),
                              height: min(200, max(86, height - 498)))
                HStack(spacing: 8) {
                    Menu {
                        ForEach(seriesPresets, id: \.0) { item in
                            Button(item.0) { s.sSumber = item.1 }
                        }
                    } label: {
                        Label(T("Ide cepat", "Quick presets"), systemImage: "lightbulb")
                            .frame(maxWidth: .infinity, minHeight: 31)
                    }.menuStyle(.borderlessButton).padding(.horizontal, 10).frame(maxWidth: .infinity, minHeight: 31)
                        .surface(.white.opacity(0.03), radius: 8)
                    Button {
                        let p = NSOpenPanel()
                        p.allowedContentTypes = [.movie, .mpeg4Movie, .plainText]
                        if p.runModal() == .OK, let u = p.url { s.sSumber = u.path }
                    } label: {
                        Label(T("Pilih berkas", "Choose file"), systemImage: "folder")
                            .frame(maxWidth: .infinity, minHeight: 31)
                    }.toolButton()
                }
            }
            field(T("Jumlah episode", "Episode count")) {
                HStack(spacing: 8) {
                    ForEach([10, 20, 30], id: \.self) { n in
                        Choice(title: "\(n) " + T("bagian", "parts"), detail: "\(n) " + T("menit", "min"), compact: true, active: s.sPart == n) {
                            s.sPart = n
                        }
                    }
                }
                Text(T("Dialog dan musik sinematik, 60 detik per bagian. Produksi dapat dilanjutkan setelah dijeda.",
                       "Dialogue and music, 60 seconds per part. Production can resume after a pause."))
                    .font(.system(size: 12)).foregroundStyle(Style.muted).fixedSize(horizontal: false, vertical: true)
            }
            visualStyle($s.sGaya)
            engine($s.sCepat)
        }
    }

    var reverseDeck: some View {
        Group {
            field(T("Tautan video YouTube", "YouTube reference URL")) {
                HStack(spacing: 9) {
                    Image(systemName: "link").foregroundStyle(Style.gold)
                    TextField("https://youtube.com/watch?v=…", text: $s.rLink)
                        .textFieldStyle(.plain).font(.system(size: 13.5))
                }.padding(13).surface(Style.inset, radius: 10)
                Text(T("Durasi dan struktur cerita mengikuti video sumber. Karakter, latar, serta dialog dibuat ulang.",
                       "Keep the source pacing and duration, with new characters, settings and dialogue."))
                    .font(.system(size: 12.5)).foregroundStyle(Style.muted).lineSpacing(2)
            }
            visualStyle($s.rGaya)
            engine($s.rCepat)
        }
    }

    var gambarDeck: some View {
        Group {
            field(T("Deskripsi gambar", "Image prompt")) {
                StudioTextBox(text: $s.gTeks, placeholder: T("Candi di tengah hutan berkabut saat fajar, pencahayaan sinematik…",
                              "A temple in a misty forest at dawn, cinematic lighting…"), height: min(270, max(150, height - 345)))
            }
            field(T("Rasio gambar", "Aspect ratio")) {
                HStack(spacing: 8) {
                    Choice(title: "9:16", detail: "Shorts", icon: "rectangle.portrait", compact: true, active: s.arah == "tegak") { s.arah = "tegak" }
                    Choice(title: "16:9", detail: "YouTube", icon: "rectangle", compact: true, active: s.arah == "mendatar") { s.arah = "mendatar" }
                    Choice(title: "1:1", detail: "Feed", icon: "square", compact: true, active: s.arah == "kotak") { s.arah = "kotak" }
                }
            }
            field(T("Jumlah variasi", "Variations")) {
                HStack(spacing: 8) {
                    ForEach(1...4, id: \.self) { n in
                        Choice(title: "\(n)", active: s.jumlah == n) { s.jumlah = n }
                    }
                }
            }
        }
    }

    private func imagePicker(_ title: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(spacing: 10) {
                Image(systemName: "photo.badge.plus").font(.system(size: 25)).foregroundStyle(Style.gold)
                Text(title).font(.system(size: 13, weight: .medium))
            }.frame(maxWidth: .infinity, minHeight: 112)
                .overlay(RoundedRectangle(cornerRadius: 11).strokeBorder(style: StrokeStyle(lineWidth: 1, dash: [5, 5]))
                    .foregroundStyle(Style.gold.opacity(0.42)))
        }.toolButton(radius: 11, flat: true)
    }

    var videoDeck: some View {
        Group {
            field(T("Gambar sumber", "Source image")) {
                if let g = s.vGambar {
                    HStack(spacing: 12) {
                        Button { hub.inspect(g) } label: {
                            MediaThumb(url: g).frame(width: 76, height: 76)
                        }.buttonStyle(.plain).help(T("Lihat foto", "View photo"))
                        Text(g.lastPathComponent).font(.system(size: 13, weight: .medium)).lineLimit(2)
                        Spacer()
                        Button(T("Ganti", "Change")) { if let f = pilihFile(banyak: false).first { s.vGambar = f } }
                    }.padding(10).surface(Style.inset, radius: 11)
                } else {
                    imagePicker(T("Pilih gambar dari Finder", "Choose image from Finder")) {
                        s.vGambar = pilihFile(banyak: false).first
                    }
                }
            }
            field(T("Arahan gerakan", "Motion prompt")) {
                StudioTextBox(text: $s.vTeks, placeholder: T("Karakter menoleh perlahan, kabut bergerak pelan…", "The character turns slowly as the fog drifts…"), height: min(190, max(95, height - 425)))
            }
            field(T("Durasi & perkiraan waktu proses", "Duration & estimated render time")) {
                HStack(spacing: 8) {
                    ForEach([3, 4, 5], id: \.self) { d in
                        Choice(title: T("\(d) dtk", "\(d) sec"), detail: "±\(d * 2 + 2)m", icon: "timer", compact: true, active: s.detik == d) { s.detik = d }
                    }
                }
            }
        }
    }

    var perbesarDeck: some View {
        Group {
            field(T("Gambar sumber", "Source images")) {
                imagePicker(s.files.isEmpty ? T("Pilih satu atau beberapa gambar", "Select one or more images") :
                             T("\(s.files.count) gambar dipilih · Ganti", "\(s.files.count) selected · Change")) {
                    let f = pilihFile(banyak: true)
                    if !f.isEmpty { s.files = f }
                }
            }
            if !s.files.isEmpty {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 78), spacing: 9)], spacing: 9) {
                    ForEach(s.files, id: \.self) { url in
                        Button { hub.inspect(url) } label: {
                            MediaThumb(url: url).frame(height: 88)
                        }.buttonStyle(.plain).help(url.lastPathComponent)
                    }
                }
            }
        }
    }

    @EnvironmentObject private var hub: MediaHub

    var galeriDeck: some View {
        VStack(alignment: .leading, spacing: 15) {
            HStack(spacing: 6) {
                ForEach(LibraryTab.allCases, id: \.rawValue) { tab in
                    Button {
                        s.hentiAudio()
                        if !hub.opened.isEmpty { hub.opened = []; hub.refresh += 1 }
                        hub.tab = tab
                    } label: {
                        Text(tab.label).font(.system(size: 12.5, weight: .semibold))
                            .frame(maxWidth: .infinity, minHeight: 33)
                    }.toolButton(hub.tab == tab && hub.opened.isEmpty)
                }
                IconControl(name: "arrow.clockwise", title: T("Muat ulang", "Refresh")) {
                    hub.opened = []
                    let folder = s.proyekDipilihGaleri?.folder
                    s.muatSemuaProyek()
                    s.proyekDipilihGaleri = s.semuaProyek.first { $0.folder == folder } ?? s.semuaProyek.first
                    hub.refresh += 1
                }
            }
            if !s.sedangJalan {
                HStack {
                    Button { hub.chooseMedia() } label: {
                        Label(T("Buka media…", "Open media…"), systemImage: "folder.badge.plus")
                            .font(.system(size: 12.5, weight: .medium)).foregroundStyle(Style.gold)
                            .padding(.horizontal, 7).frame(height: 27)
                    }.toolButton(flat: true).help(T("Buka foto dan video tanpa menyalin berkas", "View photos and videos without copying"))
                    Spacer()
                    if !hub.opened.isEmpty {
                        IconControl(name: "xmark", title: T("Kembali ke galeri", "Return to gallery")) {
                            hub.opened = []
                            hub.refresh += 1
                        }
                    } else if hub.tab != .projects && !hub.loading {
                        Text("\(hub.queue.count) " + T("berkas", "files")).font(.system(size: 12)).foregroundStyle(Style.muted)
                    }
                }
            }
            if hub.tab == .projects && hub.opened.isEmpty { projectList }
            else if s.sedangJalan {
                Text(T("Pratinjau media tersedia setelah produksi selesai.", "Media preview is available after production finishes."))
                    .foregroundStyle(Style.soft)
            } else { LibraryGrid() }
        }
    }

    private var projectList: some View {
        Group {
            if s.semuaProyek.isEmpty {
                Text(T("Belum ada proyek tersimpan.", "No saved projects yet.")).foregroundStyle(Style.soft)
            }
            LazyVStack(spacing: 8) {
                ForEach(s.semuaProyek) { item in
                    let tool = Alat(rawValue: item.kategori)
                    let active = s.proyekDipilihGaleri?.folder == item.folder
                    Button { s.hentiAudio(); s.proyekDipilihGaleri = item } label: {
                        HStack(spacing: 11) {
                            if let url = item.gambarURLs.first {
                                MediaThumb(url: url).frame(width: 50, height: 50)
                            } else {
                                Image(systemName: tool?.ikon ?? "folder").font(.system(size: 18))
                                    .frame(width: 50, height: 50).surface(Style.inset, radius: 8)
                            }
                            VStack(alignment: .leading, spacing: 5) {
                                HStack {
                                    Text(tool?.judul ?? item.kategori).foregroundStyle(Style.gold)
                                    Text(item.tanggal, style: .date).foregroundStyle(Style.muted)
                                }.font(.system(size: 11.5, weight: .medium))
                                Text(item.nama).font(.system(size: 13, weight: .medium)).foregroundStyle(Style.text).lineLimit(2)
                            }
                            Spacer(minLength: 0)
                            if item.videoURL != nil { Image(systemName: "video") }
                            if item.audioURL != nil { Image(systemName: "waveform") }
                        }.padding(10)
                    }.toolButton(active, radius: 11).help(item.nama)
                }
            }
        }
    }

    var otakDeck: some View {
        Group {
            Heading(title: T("Model penulis naskah", "Writing model"), icon: "cpu")
            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 12), count: largeUtility ? 2 : 1), spacing: 12) {
                ForEach(DAFTAR_OTAK) { o in
                    let active = s.otak == o.id
                    Button { s.pilihOtak(o.id) } label: {
                        HStack(spacing: 13) {
                            Image(systemName: o.ikon).font(.system(size: 16)).foregroundStyle(active ? Style.gold : Style.soft)
                                .frame(width: 38, height: 38).surface(Style.inset, radius: 10)
                            VStack(alignment: .leading, spacing: 4) {
                                Text(o.nama).font(.system(size: 14, weight: .semibold)).foregroundStyle(Style.text)
                                Text(o.sub).font(.system(size: 12)).foregroundStyle(Style.soft)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            Spacer(minLength: 0)
                            Image(systemName: active ? "checkmark.circle.fill" : "circle").foregroundStyle(active ? Style.gold : Style.muted)
                        }.padding(14).frame(minHeight: 84)
                    }.toolButton(active, radius: 12)
                }
            }
        }
    }

    var pengaturanDeck: some View {
        Group {
            field(T("Bahasa antarmuka", "Interface language")) {
                HStack(spacing: 8) {
                    Choice(title: "Indonesia", icon: "globe", active: s.bahasa == "id") { s.bahasa = "id" }
                    Choice(title: "English", icon: "globe", active: s.bahasa == "en") { s.bahasa = "en" }
                }.frame(maxWidth: 372)
            }
            Rectangle().fill(Style.line).frame(height: 1)
            field(T("Lokasi folder", "Folder locations")) {
                VStack(alignment: .leading, spacing: 12) {
                    Label("AI · \(AI)", systemImage: "internaldrive")
                    Label("Output · \(HASIL)", systemImage: "folder")
                }
                .font(.system(size: 12.5, design: .monospaced)).foregroundStyle(Style.soft)
                .textSelection(.enabled).padding(14).frame(maxWidth: .infinity, alignment: .leading)
                .surface(Style.inset, radius: 10)
                Button { NSWorkspace.shared.open(URL(fileURLWithPath: HASIL)) } label: {
                    Label(T("Buka folder hasil", "Open output folder"), systemImage: "folder")
                        .padding(.horizontal, 12).frame(height: 34)
                }.toolButton()
            }
            Rectangle().fill(Style.line).frame(height: 1)
            field("RIXSUN AI Studio Local · v\(VERSI)") {
                HStack {
                    Button { s.cekPembaruan() } label: {
                        Label(T("Cek pembaruan", "Check for updates"), systemImage: "arrow.clockwise")
                            .padding(.horizontal, 12).frame(height: 34)
                    }.toolButton()
                    if let v = s.cekVersi { Text(v).font(.system(size: 12)).foregroundStyle(Style.soft) }
                }
            }
        }
    }

    var dukungDeck: some View {
        VStack(alignment: .leading, spacing: 18) {
            Brand()
            Text(T("Dukungan Anda membantu pengembangan fitur baru untuk RIXSUN AI Studio Local di Mac.",
                   "Your support helps bring new features to RIXSUN AI Studio Local on Mac."))
                .font(.system(size: 15)).foregroundStyle(Style.text).lineSpacing(3).frame(maxWidth: 360, alignment: .leading)
            if let u = URL(string: s.donasi.saweria), !s.donasi.saweria.isEmpty {
                Button { NSWorkspace.shared.open(u) } label: {
                    Label(T("Donasi via Saweria", "Donate via Saweria"), systemImage: "heart")
                }.buttonStyle(MainButtonStyle()).frame(maxWidth: 230)
            }
        }.padding(largeUtility ? 28 : 8)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background {
                if largeUtility {
                    ZStack {
                        Matte()
                        LinearGradient(colors: [Style.inset, Style.inset.opacity(0.82), Style.inset.opacity(0.13)],
                                       startPoint: .leading, endPoint: .trailing)
                    }.clipShape(RoundedRectangle(cornerRadius: 12))
                }
            }
    }
}

func pilihFile(banyak: Bool) -> [URL] {
    let p = NSOpenPanel()
    p.allowedContentTypes = [.image]; p.allowsMultipleSelection = banyak; p.canChooseDirectories = false
    p.directoryURL = URL(fileURLWithPath: HASIL)
    return p.runModal() == .OK ? p.urls : []
}


// MARK: - Window

struct Utama: View {
    @EnvironmentObject var s: Studio
    @StateObject private var hub = MediaHub()

    var body: some View {
        GeometryReader { geo in
            let compact = geo.size.width < 1150
            let inset: CGFloat = compact ? 16 : 22
            let sidebar: CGFloat = compact ? 184 : 193
            let available = geo.size.width - sidebar - inset * 3
            let height = geo.size.height - 79 - inset
            let utility = !s.sedangJalan && [.otak, .pengaturan, .dukung].contains(s.alat)
            HStack(spacing: 0) {
                Sidebar().frame(width: sidebar)
                VStack(spacing: 0) {
                    Toolbar()
                    HStack(alignment: .top, spacing: inset) {
                        LeftControlDeck(height: height)
                            .frame(width: utility ? nil : min(494, max(372, available * 0.445)))
                        if !utility { LiveStudioStage(height: height) }
                    }.frame(maxWidth: .infinity, maxHeight: .infinity)
                }
                .padding(.horizontal, inset).padding(.bottom, inset)
            }
            .frame(width: geo.size.width, height: geo.size.height)
        }
        .disabled(hub.expanded)
        .overlay {
            if hub.expanded {
                Viewer(wide: true).padding(.horizontal, 24).padding(.vertical, 16)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Style.base.ignoresSafeArea())
                    .onExitCommand { hub.close() }
            }
        }
        .environmentObject(hub)
        .onChange(of: s.alat) { _, _ in hub.close() }
        .onReceive(NotificationCenter.default.publisher(for: NSWindow.didExitFullScreenNotification)) { event in
            hub.leaveFullScreen(event.object as? NSWindow)
        }
        .onDisappear { hub.reset() }
        .overlay(alignment: .bottom) {
            if let p = s.pesan {
                Label(p, systemImage: s.pesanError ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundStyle(s.pesanError ? Style.rose : Style.mint)
                    .padding(.horizontal, 18).padding(.vertical, 12)
                    .surface(Style.rail, radius: 12, stroke: (s.pesanError ? Style.rose : Style.mint).opacity(0.46))
                    .shadow(color: .black.opacity(0.4), radius: 10, y: 6)
                    .frame(maxWidth: 520).padding(.bottom, 18).allowsHitTesting(false)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
        }
        .foregroundStyle(Style.text).tint(Style.gold)
        .background(Style.base.ignoresSafeArea())
        .preferredColorScheme(.dark)
        .frame(minWidth: 1040, minHeight: 700)
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in s.segarkan() }
    }
}


final class Delegasi: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

@main
struct AIStudioApp: App {
    @NSApplicationDelegateAdaptor(Delegasi.self) var delegasi
    @StateObject var studio = Studio()
    var body: some Scene {
        Window("RIXSUN AI Studio Local", id: "utama") {
            Utama().environmentObject(studio).id(studio.bahasa)
        }
        .windowStyle(.hiddenTitleBar)
        .defaultSize(width: 1230, height: 790)
        .commands {
            CommandGroup(replacing: .appSettings) {
                Button(T("Pengaturan…", "Settings…")) { studio.alat = .pengaturan }.keyboardShortcut(",", modifiers: .command)
            }
        }
    }
}
