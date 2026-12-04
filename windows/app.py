"""RIXSUN AI Studio Local — Windows Edition (Identical Feature Set to Mac)."""
import json
import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from PIL import Image, ImageOps, ImageTk

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from windows.pipeline import (
    animate_image_to_video,
    detect_vram_gb,
    generate_single_image,
    run_pipeline,
    upscale_image_file,
)

APPDATA = Path(os.environ.get("APPDATA", Path.home())) / "RIXSUN AI Studio"
CONFIG_PATH = APPDATA / "config.json"
DEFAULT_OUTPUT = Path.home() / "Videos" / "RIXSUN AI Studio"
BRAIN_MODELS = {"gemma3:4b", "gemma3:12b"}


def load_config():
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {
            "profile": "lite",
            "brain_model": "gemma3:4b",
            "visual_style": "realistis",
            "motion_mode": "fast",
            "output_root": str(DEFAULT_OUTPUT),
            "tts_backend": "sapi",
        }


def save_config(config):
    APPDATA.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


class StudioApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("RIXSUN AI Studio Local (Windows)")
        self.geometry("1160x820")
        self.minsize(1020, 720)
        self.config_data = load_config()
        vram = detect_vram_gb()
        self.vram = vram

        profile = self.config_data.get("profile")
        if profile not in ("standard", "lite") or (0 < vram < 10 and profile == "standard"):
            profile = "standard" if vram >= 10 else "lite"
        self.profile = tk.StringVar(value=profile)

        brain_model = self.config_data.get("brain_model")
        if brain_model not in BRAIN_MODELS or (0 < vram < 10 and brain_model == "gemma3:12b"):
            brain_model = "gemma3:12b" if profile == "standard" else "gemma3:4b"
        self.brain_model = tk.StringVar(value=brain_model)
        self.brain_loading = False
        self.brain_radios = []

        self.visual_style = tk.StringVar(value=self.config_data.get("visual_style", "realistis"))
        self.motion_mode = tk.StringVar(value=self.config_data.get("motion_mode", "fast"))
        self.topic = tk.StringVar()
        self.output_root = tk.StringVar(value=self.config_data.get("output_root", str(DEFAULT_OUTPUT)))

        self.voice_profile = tk.StringVar(value=self.config_data.get("voice_profile", ""))
        backend = self.config_data.get("tts_backend", "sapi")
        if backend == "voicestudio" and self.voice_profile.get().strip().casefold() in ("", "omnivoice"):
            backend = "sapi"
        self.tts_backend = tk.StringVar(value=backend)
        self.tts_model = tk.StringVar(value=self.config_data.get("tts_model", "omnivoice"))
        self.tts_base_url = tk.StringVar(value=self.config_data.get("tts_base_url", "http://127.0.0.1:3900"))

        self.image_prompt = tk.StringVar()
        self.image_aspect = tk.StringVar(value="tegak")
        self.image_style = tk.StringVar(value="realistis")
        self.image_path = tk.StringVar(value=str(Path(self.output_root.get()) / "gambar.png"))

        self.video_source = tk.StringVar()
        self.video_seconds = tk.IntVar(value=4)
        self.video_dest = tk.StringVar(value=str(Path(self.output_root.get()) / "video_ai.mp4"))

        self.upscale_source = tk.StringVar()

        self.busy = False
        self._build(vram)
        self.after(500, self._ensure_brain_model)

    def _build(self, vram):
        self.configure(background="#10121d")
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Root.TFrame", background="#10121d")
        style.configure("Sidebar.TFrame", background="#0b0d16")
        style.configure("Card.TFrame", background="#1b1e2b")
        style.configure("TLabel", background="#10121d", foreground="#f2f3f8", font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background="#10121d", foreground="#a6a9b8", font=("Segoe UI", 9))
        style.configure("Sidebar.TLabel", background="#0b0d16", foreground="#f2f3f8")
        style.configure("SidebarMuted.TLabel", background="#0b0d16", foreground="#888c9d", font=("Segoe UI", 9))
        style.configure("PageTitle.TLabel", background="#10121d", foreground="#ffffff", font=("Segoe UI", 22, "bold"))
        style.configure("PageSub.TLabel", background="#10121d", foreground="#a6a9b8", font=("Segoe UI", 10))
        style.configure("CardTitle.TLabel", background="#1b1e2b", foreground="#ffffff", font=("Segoe UI", 11, "bold"))
        style.configure("CardBody.TLabel", background="#1b1e2b", foreground="#b8bbca", font=("Segoe UI", 9))
        style.configure("TEntry", fieldbackground="#11141f", foreground="#ffffff", padding=8, borderwidth=1)
        style.configure("TButton", background="#292d3d", foreground="#ffffff", padding=(12, 8), borderwidth=0, font=("Segoe UI", 9, "bold"))
        style.map("TButton", background=[("active", "#393e52")], foreground=[("disabled", "#777b89")])
        style.configure("Primary.TButton", background="#e34d79", foreground="#ffffff", padding=(18, 10), borderwidth=0, font=("Segoe UI", 10, "bold"))
        style.map("Primary.TButton", background=[("active", "#f56a91")])
        style.configure("TRadiobutton", background="#1b1e2b", foreground="#f2f3f8", padding=5, font=("Segoe UI", 9))

        shell = ttk.Frame(self, style="Root.TFrame")
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(1, weight=1)
        shell.rowconfigure(0, weight=1)

        sidebar = ttk.Frame(shell, style="Sidebar.TFrame", padding=(18, 24))
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.configure(width=245)
        sidebar.grid_propagate(False)

        ttk.Label(sidebar, text="RIXSUN", style="Sidebar.TLabel", font=("Segoe UI Black", 23)).pack(anchor="w")
        ttk.Label(sidebar, text="AI STUDIO LOCAL", style="Sidebar.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 2))
        ttk.Label(sidebar, text="100% ON THIS PC (WINDOWS)", style="SidebarMuted.TLabel").pack(anchor="w", pady=(0, 24))

        self.nav_buttons = {}
        nav_items = (
            ("content", "YouTube Shorts Content", "▶"),
            ("image", "Create Image", "▧"),
            ("video", "Image → Video", "▣"),
            ("upscale", "Upscale Image", "⌕"),
        )
        for key, label, icon in nav_items:
            btn = tk.Button(
                sidebar, text=f"{icon}   {label}", anchor="w", padx=12, pady=11,
                relief="flat", borderwidth=0, cursor="hand2", font=("Segoe UI", 10, "bold"),
                background="#0b0d16", foreground="#e8e9f0", activebackground="#252033",
                activeforeground="#ffffff", command=lambda p=key: self._show_page(p),
            )
            btn.pack(fill="x", pady=3)
            self.nav_buttons[key] = btn

        support = tk.Button(
            sidebar, text="♥   Support the Dev", anchor="w", padx=12, pady=10,
            relief="flat", borderwidth=0, cursor="hand2", font=("Segoe UI", 9, "bold"),
            background="#4a1d39", foreground="#ffffff", activebackground="#6b2a4d",
            activeforeground="#ffffff", command=lambda: webbrowser.open("https://saweria.co/Rixsun"),
        )

        sidebar_bottom = ttk.Frame(sidebar, style="Sidebar.TFrame")
        ttk.Label(sidebar_bottom, text="AI BRAIN", style="SidebarMuted.TLabel", font=("Segoe UI", 8, "bold")).pack(anchor="w")
        brain_name = "Gemma 3 12B" if self.brain_model.get() == "gemma3:12b" else "Gemma 3 4B"
        self.brain_label = ttk.Label(sidebar_bottom, text=brain_name, style="Sidebar.TLabel", font=("Segoe UI", 10, "bold"), cursor="hand2")
        self.brain_label.pack(anchor="w", pady=(2, 2))
        self.brain_label.bind("<Button-1>", lambda _e: self._show_page("settings"))
        gpu_text = f"NVIDIA GPU · {vram} GB VRAM" if vram else "CPU Mode (No CUDA GPU)"
        ttk.Label(sidebar_bottom, text=gpu_text, style="SidebarMuted.TLabel", wraplength=200).pack(anchor="w", pady=(2, 0))

        side_actions = ttk.Frame(sidebar, style="Sidebar.TFrame")
        side_actions.pack(side="bottom", fill="x", pady=(10, 4))
        tk.Button(side_actions, text="▰  Output folder", anchor="w", padx=5, pady=7, relief="flat", borderwidth=0,
                  background="#0b0d16", foreground="#c0c2ce", activebackground="#252033",
                  command=self._open_output).pack(side="left", fill="x", expand=True)
        tk.Button(side_actions, text="⚙", width=3, pady=6, relief="flat", borderwidth=0,
                  background="#252033", foreground="#ffffff", activebackground="#39364d",
                  command=lambda: self._show_page("settings")).pack(side="right")
        sidebar_bottom.pack(side="bottom", fill="x")
        support.pack(side="bottom", fill="x", pady=(0, 12))

        main = ttk.Frame(shell, style="Root.TFrame", padding=(26, 20, 26, 16))
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)

        self.page_title = tk.StringVar()
        self.page_subtitle = tk.StringVar()
        header = ttk.Frame(main, style="Root.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        self.page_icon = tk.Label(header, text="▶", width=2, height=1, font=("Segoe UI Symbol", 20, "bold"),
                                  background="#f05b78", foreground="#ffffff", padx=8, pady=6)
        self.page_icon.pack(side="left", padx=(0, 14))
        title_box = ttk.Frame(header, style="Root.TFrame")
        title_box.pack(side="left", fill="x", expand=True)
        ttk.Label(title_box, textvariable=self.page_title, style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(title_box, textvariable=self.page_subtitle, style="PageSub.TLabel").pack(anchor="w", pady=(2, 0))

        self.page_container = ttk.Frame(main, style="Root.TFrame")
        self.page_container.grid(row=1, column=0, sticky="nsew", pady=(14, 10))
        self.page_container.columnconfigure(0, weight=1)
        self.page_container.rowconfigure(0, weight=1)

        self.content_wrap = ttk.Frame(self.page_container, style="Root.TFrame")
        self.content_wrap.columnconfigure(0, weight=1)
        self.content_wrap.rowconfigure(0, weight=1)
        self.content_tab = tk.Canvas(self.content_wrap, highlightthickness=0, bd=0, bg="#170e2a")
        self.content_tab.grid(row=0, column=0, sticky="nsew")
        self.content_scrollbar = ttk.Scrollbar(self.content_wrap, orient="vertical", command=self.content_tab.yview)
        self.content_scrollbar.grid(row=0, column=1, sticky="ns")
        self.content_tab.configure(yscrollcommand=self.content_scrollbar.set)

        self.image_tab = ttk.Frame(self.page_container, style="Root.TFrame")
        self.video_tab = ttk.Frame(self.page_container, style="Root.TFrame")
        self.upscale_tab = ttk.Frame(self.page_container, style="Root.TFrame")

        self.settings_wrap = ttk.Frame(self.page_container, style="Root.TFrame")
        self.settings_wrap.columnconfigure(0, weight=1)
        self.settings_wrap.rowconfigure(0, weight=1)
        self.settings_canvas = tk.Canvas(self.settings_wrap, highlightthickness=0, bd=0, bg="#10121d")
        self.settings_canvas.grid(row=0, column=0, sticky="nsew")
        self.settings_scrollbar = ttk.Scrollbar(self.settings_wrap, orient="vertical", command=self.settings_canvas.yview)
        self.settings_scrollbar.grid(row=0, column=1, sticky="ns")
        self.settings_canvas.configure(yscrollcommand=self.settings_scrollbar.set)
        self.settings_tab = ttk.Frame(self.settings_canvas, style="Root.TFrame")
        self.settings_window = self.settings_canvas.create_window((0, 0), window=self.settings_tab, anchor="nw")
        self.settings_tab.bind("<Configure>", lambda _e: self.settings_canvas.configure(scrollregion=self.settings_canvas.bbox("all")))
        self.settings_canvas.bind("<Configure>", lambda e: self.settings_canvas.itemconfigure(self.settings_window, width=e.width))

        self.page_frames = {
            "content": self.content_wrap,
            "image": self.image_tab,
            "video": self.video_tab,
            "upscale": self.upscale_tab,
            "settings": self.settings_wrap,
        }
        self._build_content()
        self._build_image()
        self._build_video()
        self._build_upscale()
        self._build_settings()

        for page in self.page_frames.values():
            page.grid(row=0, column=0, sticky="nsew")

        self.content_tab.bind("<MouseWheel>", self._scroll_content)
        self.topic_box.bind("<MouseWheel>", self._scroll_content)
        self.settings_canvas.bind("<MouseWheel>", self._scroll_settings)
        self._show_page("content")

        self.log = scrolledtext.ScrolledText(main, height=6, wrap="word", state="disabled", font=("Consolas", 9),
                                             background="#0b0d16", foreground="#d9dbe5", insertbackground="#ffffff",
                                             relief="flat", borderwidth=0, padx=10, pady=8)
        self.log.grid(row=2, column=0, sticky="ew")
        self.status = tk.StringVar(value="Siap")
        ttk.Label(main, textvariable=self.status, style="Muted.TLabel", anchor="w").grid(row=3, column=0, sticky="ew", pady=(6, 0))

    def _show_page(self, page):
        titles = {
            "content": ("YouTube Shorts Content", "Topic → Shorts video and upload metadata"),
            "image": ("Create Image", "Text → image with SDXL / SDXL Turbo"),
            "video": ("Image → Video", "Animate an image with Stable Video Diffusion (CUDA)"),
            "upscale": ("Upscale Image", "2x sharper high-resolution PNG"),
            "settings": ("Settings", "Configure GPU profile, AI brain, voice & output folder"),
        }
        self.page_title.set(titles[page][0])
        self.page_subtitle.set(titles[page][1])
        self.page_icon.configure(
            text={"content": "▶", "image": "▧", "video": "▣", "upscale": "⌕", "settings": "⚙"}[page],
            background={"content": "#f05b78", "image": "#aa62eb", "video": "#2b8ce6", "upscale": "#28b463", "settings": "#397de8"}[page],
        )
        self.page_frames[page].tkraise()
        for key, btn in self.nav_buttons.items():
            btn.configure(background="#252033" if key == page else "#0b0d16",
                          foreground="#ffffff" if key == page else "#b6b8c5")

    @staticmethod
    def _card(parent, title):
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        card.pack(fill="x", pady=(0, 12))
        ttk.Label(card, text=title, style="CardTitle.TLabel").pack(anchor="w", pady=(0, 8))
        return card

    def _build_content(self):
        frame = self.content_tab
        self.content_bg = None
        try:
            self.content_bg = Image.open(Path(__file__).with_name("Latar.jpg")).convert("RGB")
        except OSError:
            pass
        self.topic_box = tk.Text(frame, height=3, wrap="word", font=("Segoe UI", 11),
                                 background="#181225", foreground="#ffffff", insertbackground="#ffffff",
                                 relief="flat", borderwidth=0, padx=12, pady=10)
        self.topic_box.bind("<KeyRelease>", self._topic_changed)
        self.topic_placeholder = None
        self.content_button = tk.Button(
            frame, text="▶  Create Content", command=self._start_content, cursor="hand2",
            relief="flat", borderwidth=0, padx=22, pady=10, font=("Segoe UI", 10, "bold"),
            background="#e34d79", foreground="#ffffff", activebackground="#f56a91", activeforeground="#ffffff",
        )
        self.content_tab.bind("<Configure>", self._draw_content)
        self._draw_content()

    def _topic_changed(self, _e=None):
        self.topic.set(self.topic_box.get("1.0", "end-1c").strip())
        if self.topic_placeholder is not None:
            self.content_tab.itemconfigure(self.topic_placeholder, state="hidden" if self.topic.get() else "normal")

    def _scroll_content(self, event):
        self.content_tab.yview_scroll(int(-1 * (event.delta / 120)), "units")
        return "break"

    def _scroll_settings(self, event):
        self.settings_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        return "break"

    def _round_card(self, canvas, x1, y1, x2, y2, fill="#251633", outline="#5b466b", width=1, tag=None):
        radius = 16
        points = [x1 + radius, y1, x2 - radius, y1, x2, y1 + radius, x2, y2 - radius,
                  x2 - radius, y2, x1 + radius, y2, x1, y2 - radius, x1, y1 + radius]
        kw = {"smooth": True, "splinesteps": 12, "fill": fill, "outline": outline, "width": width}
        if tag:
            kw["tags"] = (tag,)
        return canvas.create_polygon(points, **kw)

    def _set_style(self, st):
        self.visual_style.set(st)
        self._save()
        self._draw_content()

    def _set_motion(self, mm):
        self.motion_mode.set(mm)
        self._save()
        self._draw_content()

    def _draw_content(self, _e=None):
        canvas = self.content_tab
        width, height = max(720, canvas.winfo_width()), max(620, canvas.winfo_height())
        canvas.delete("all")
        if self.content_bg is not None:
            image = ImageOps.fit(self.content_bg, (width, height), method=Image.Resampling.LANCZOS)
            shade = Image.new("RGB", image.size, (12, 7, 27))
            image = Image.blend(image, shade, 0.42)
            self.content_photo = ImageTk.PhotoImage(image)
            canvas.create_image(0, 0, image=self.content_photo, anchor="nw")
        else:
            canvas.configure(background="#170e2a")

        margin = 12
        card_width = width - margin * 2
        x1, x2 = margin, width - margin
        y = 8

        self._round_card(canvas, x1, y, x2, y + 108, fill="#241631", outline="#5b466b")
        canvas.create_text(x1 + 18, y + 18, text="TOPIC", anchor="w", fill="#b8aac9", font=("Segoe UI", 9, "bold"))
        self.topic_box_window = canvas.create_window(x1 + 18, y + 38, anchor="nw", width=card_width - 36, height=56, window=self.topic_box)
        self.topic_placeholder = canvas.create_text(x1 + 32, y + 52, text="Example: history of phones, origin of coffee, why the sky is blue",
                                                    anchor="nw", fill="#80758e", font=("Segoe UI", 10), state="hidden" if self.topic.get() else "normal")
        y += 118

        self._round_card(canvas, x1, y, x2, y + 114, fill="#241631", outline="#5b466b")
        canvas.create_text(x1 + 18, y + 18, text="VISUAL STYLE", anchor="w", fill="#b8aac9", font=("Segoe UI", 9, "bold"))
        gap = 10
        sw = (card_width - 36 - gap * 2) / 3
        styles = [
            ("2d", "◌  2D Vector", "Flat motion graphics", "#1c3b4d", "#33d6ff"),
            ("3d", "❖  3D Render", "Stylized 3D animation", "#382154", "#b86bff"),
            ("realistis", "▣  Photorealistic", "Realistic people & scenes", "#1b4232", "#38e07b"),
        ]
        cur_style = self.visual_style.get()
        for idx, (skey, stitle, ssub, active_fill, active_border) in enumerate(styles):
            sx1 = x1 + 18 + idx * (sw + gap)
            sx2 = sx1 + sw
            active = cur_style == skey
            tag = f"style_{skey}"
            self._round_card(
                canvas, sx1, y + 36, sx2, y + 100,
                fill=active_fill if active else "#291b35",
                outline=active_border if active else "#51425e",
                width=2 if active else 1, tag=tag,
            )
            canvas.create_text(sx1 + 14, y + 54, text=stitle, anchor="w",
                               fill="#ffffff" if active else "#c5b8d0", font=("Segoe UI", 10, "bold"), tags=(tag,))
            canvas.create_text(sx1 + 14, y + 78, text=ssub, anchor="w",
                               fill="#d7c4d9" if active else "#8f839b", font=("Segoe UI", 8), tags=(tag,))
            canvas.tag_bind(tag, "<Button-1>", lambda _e, k=skey: self._set_style(k))
        y += 124

        self._round_card(canvas, x1, y, x2, y + 114, fill="#241631", outline="#5b466b")
        canvas.create_text(x1 + 18, y + 18, text="MOTION MODE", anchor="w", fill="#b8aac9", font=("Segoe UI", 9, "bold"))
        mw = (card_width - 36 - gap) / 2
        motions = [
            ("ai", "✦  AI video", "Real motion in every scene (SVD CUDA)", "#4d2145", "#ff3c78"),
            ("fast", "◌  Fast", "Images + slow zoom · faster render", "#4a2c18", "#ff9f43"),
        ]
        cur_motion = self.motion_mode.get()
        for idx, (mkey, mtitle, msub, active_fill, active_border) in enumerate(motions):
            mx1 = x1 + 18 + idx * (mw + gap)
            mx2 = mx1 + mw
            active = cur_motion == mkey
            tag = f"motion_{mkey}"
            self._round_card(
                canvas, mx1, y + 36, mx2, y + 100,
                fill=active_fill if active else "#291b35",
                outline=active_border if active else "#51425e",
                width=2 if active else 1, tag=tag,
            )
            canvas.create_text(mx1 + 14, y + 54, text=mtitle, anchor="w",
                               fill="#ffffff" if active else "#c5b8d0", font=("Segoe UI", 10, "bold"), tags=(tag,))
            canvas.create_text(mx1 + 14, y + 78, text=msub, anchor="w",
                               fill="#d7c4d9" if active else "#8f839b", font=("Segoe UI", 8), tags=(tag,))
            canvas.tag_bind(tag, "<Button-1>", lambda _e, k=mkey: self._set_motion(k))
        y += 124

        self._round_card(canvas, x1, y, x2, y + 108, fill="#241631", outline="#5b466b")
        canvas.create_text(x1 + 18, y + 18, text="WORKFLOW", anchor="w", fill="#b8aac9", font=("Segoe UI", 9, "bold"))
        steps = [
            ("≡", "Script", "Gemma 3 12B" if self.brain_model.get() == "gemma3:12b" else "Gemma 3 4B"),
            ("♫", "Voice", "VoiceStudio" if self.tts_backend.get() == "voicestudio" else "Windows Local"),
            ("▧", "Images", "SDXL" if self.profile.get() == "standard" else "SDXL Turbo"),
            ("▣", "Video", "SVD CUDA" if cur_motion == "ai" else "Smooth Zoom"),
            ("▰", "Assemble", "MP4"),
        ]
        inner_width = card_width - 42
        col_width = inner_width / len(steps)
        for index, (icon, label, detail) in enumerate(steps):
            center_x = x1 + 21 + col_width * (index + 0.5)
            canvas.create_text(center_x, y + 44, text=icon, fill="#f4ebfb", font=("Segoe UI Symbol", 16, "bold"))
            canvas.create_text(center_x, y + 68, text=label, fill="#ffffff", font=("Segoe UI", 9, "bold"))
            canvas.create_text(center_x, y + 86, text=detail, fill="#b8aac9", font=("Segoe UI", 8))
            if index < len(steps) - 1:
                canvas.create_text(x1 + 21 + col_width * (index + 1), y + 68, text="›", fill="#80758e", font=("Segoe UI", 13))
        y += 118

        canvas.create_text(x1 + 4, y + 20, text="RTX 3060 CUDA ready · Indonesian narration & auto-subtitles", anchor="w", fill="#b8aac9", font=("Segoe UI", 8))
        canvas.create_window(x2 - 4, y + 20, anchor="e", window=self.content_button)
        canvas.configure(scrollregion=(0, 0, width, y + 48))

    def _build_image(self):
        frame = self.image_tab
        card = self._card(frame, "Description (English or Indonesian)")
        ttk.Entry(card, textvariable=self.image_prompt).pack(fill="x", pady=(0, 10))
        row_opt = ttk.Frame(card, style="Card.TFrame")
        row_opt.pack(fill="x", pady=(0, 10))
        for val, lbl in (("realistis", "Photorealistic"), ("3d", "3D Render"), ("2d", "2D Vector"), ("none", "Raw Prompt")):
            ttk.Radiobutton(row_opt, text=lbl, variable=self.image_style, value=val).pack(side="left", padx=(0, 12))
        row_ar = ttk.Frame(card, style="Card.TFrame")
        row_ar.pack(fill="x", pady=(0, 10))
        for val, lbl in (("tegak", "Vertical 9:16"), ("mendatar", "Landscape 16:9"), ("kotak", "Square 1:1")):
            ttk.Radiobutton(row_ar, text=lbl, variable=self.image_aspect, value=val).pack(side="left", padx=(0, 12))
        ttk.Label(card, text="Save as", style="CardBody.TLabel").pack(anchor="w", pady=(0, 4))
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Entry(row, textvariable=self.image_path).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse…", command=self._choose_image_path).pack(side="left", padx=(8, 0))
        ttk.Button(frame, text="▶  Create Image", style="Primary.TButton", command=self._start_image).pack(anchor="w", pady=(2, 0))

    def _build_video(self):
        frame = self.video_tab
        card = self._card(frame, "Source Image (PNG / JPG)")
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=(0, 10))
        ttk.Entry(row, textvariable=self.video_source).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Choose Image…", command=self._choose_video_source).pack(side="left", padx=(8, 0))
        row_d = ttk.Frame(card, style="Card.TFrame")
        row_d.pack(fill="x", pady=(0, 10))
        ttk.Label(row_d, text="Duration:", style="CardBody.TLabel").pack(side="left", padx=(0, 10))
        ttk.Radiobutton(row_d, text="2 seconds (14 frames · 6GB VRAM)", variable=self.video_seconds, value=2).pack(side="left", padx=(0, 12))
        ttk.Radiobutton(row_d, text="4 seconds (25 frames · 12GB VRAM)", variable=self.video_seconds, value=4).pack(side="left")
        ttk.Label(card, text="Save MP4 as", style="CardBody.TLabel").pack(anchor="w", pady=(0, 4))
        row_o = ttk.Frame(card, style="Card.TFrame")
        row_o.pack(fill="x")
        ttk.Entry(row_o, textvariable=self.video_dest).pack(side="left", fill="x", expand=True)
        ttk.Button(row_o, text="Browse…", command=self._choose_video_dest).pack(side="left", padx=(8, 0))
        ttk.Button(frame, text="▶  Generate Video (SVD CUDA)", style="Primary.TButton", command=self._start_video).pack(anchor="w", pady=(2, 0))

    def _build_upscale(self):
        frame = self.upscale_tab
        card = self._card(frame, "Select Image to Upscale 2x")
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=(0, 8))
        ttk.Entry(row, textvariable=self.upscale_source).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Choose Image…", command=self._choose_upscale_source).pack(side="left", padx=(8, 0))
        ttk.Label(card, text="Output is saved next to the original file with suffix _2x.png.", style="CardBody.TLabel").pack(anchor="w")
        ttk.Button(frame, text="▶  Upscale 2x", style="Primary.TButton", command=self._start_upscale).pack(anchor="w", pady=(2, 0))

    def _build_settings(self):
        frame = self.settings_tab
        frame.columnconfigure(0, weight=1)

        profile_card = self._card(frame, "GPU Image Profile (RTX 3060 6GB = Lite)")
        ttk.Radiobutton(
            profile_card, text="1. Standard: NVIDIA RTX 12 GB+ VRAM (SDXL 1.0 High Detail)",
            variable=self.profile, value="standard", command=self._profile_changed,
        ).pack(anchor="w", pady=(2, 2))
        ttk.Radiobutton(
            profile_card, text="2. Lite: GPU 6 GB VRAM or CPU (SDXL Turbo Fast)",
            variable=self.profile, value="lite", command=self._profile_changed,
        ).pack(anchor="w", pady=(2, 4))
        gpu_text = f"Detected GPU: NVIDIA ({self.vram} GB VRAM)" if self.vram else "No NVIDIA GPU detected"
        ttk.Label(profile_card, text=gpu_text, style="CardBody.TLabel").pack(anchor="w", pady=(4, 0))

        brain_card = self._card(frame, "AI Brain · Text Model (Ollama)")
        for model, label in (
            ("gemma3:4b", "Gemma 3 4B (~3.4 GB · Recommended for RTX 3060 6GB)"),
            ("gemma3:12b", "Gemma 3 12B (~8.2 GB · Recommended for 12GB+ VRAM)"),
        ):
            radio = ttk.Radiobutton(brain_card, text=label, variable=self.brain_model, value=model, command=self._brain_changed)
            radio.pack(anchor="w", pady=3)
            self.brain_radios.append(radio)

        output_card = self._card(frame, "Output Folder")
        output_row = ttk.Frame(output_card, style="Card.TFrame")
        output_row.pack(fill="x")
        ttk.Entry(output_row, textvariable=self.output_root).pack(side="left", fill="x", expand=True)
        ttk.Button(output_row, text="Browse…", command=self._choose_output).pack(side="left", padx=(8, 0))

        voice_card = self._card(frame, "Voice / Narrator")
        ttk.Radiobutton(voice_card, text="Windows Local Voice (SAPI - ready out of the box)",
                        variable=self.tts_backend, value="sapi", command=self._voice_backend_changed).pack(anchor="w")
        ttk.Radiobutton(voice_card, text="VoiceStudio Local (OmniVoice - requires VoiceStudio Profile ID)",
                        variable=self.tts_backend, value="voicestudio", command=self._voice_backend_changed).pack(anchor="w")
        self.voice_entries = [
            self._setting_row(voice_card, "API Base URL", self.tts_base_url),
            self._setting_row(voice_card, "Voice Model", self.tts_model),
            self._setting_row(voice_card, "VoiceStudio Profile ID", self.voice_profile),
        ]
        self._update_voice_controls()
        ttk.Button(frame, text="Save Settings", style="Primary.TButton", command=self._save).pack(anchor="w", pady=(2, 0))

    @staticmethod
    def _setting_row(parent, label, variable):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, style="CardBody.TLabel", width=22).pack(side="left")
        entry = ttk.Entry(row, textvariable=variable)
        entry.pack(side="left", fill="x", expand=True)
        return entry

    def _update_voice_controls(self):
        enabled = self.tts_backend.get() == "voicestudio"
        for entry in self.voice_entries:
            entry.configure(state="normal" if enabled else "disabled")

    def _voice_backend_changed(self):
        self._update_voice_controls()
        self._save()
        self._draw_content()

    def _profile_changed(self):
        self.config_data["profile"] = self.profile.get()
        self._save()
        self._draw_content()

    def _brain_changed(self):
        self.config_data["brain_model"] = self.brain_model.get()
        self._save()
        self.brain_label.configure(text="Gemma 3 12B" if self.brain_model.get() == "gemma3:12b" else "Gemma 3 4B")
        self._draw_content()
        self._ensure_brain_model()

    def _ensure_brain_model(self):
        if self.brain_loading:
            return
        model = self.brain_model.get()
        self.brain_loading = True
        self.content_button.configure(state="disabled")
        for radio in self.brain_radios:
            radio.configure(state="disabled")
        self._append(f"Memeriksa model {model}...")

        def ensure_model():
            try:
                executable = shutil.which("ollama")
                if not executable:
                    self.after(0, self._brain_model_ready, "Ollama tidak ditemukan. Jalankan install.cmd.")
                    return
                listed = subprocess.run([executable, "list"], capture_output=True, text=True, errors="replace")
                if listed.returncode == 0 and model in listed.stdout:
                    self.after(0, self._brain_model_ready, f"Model {model} siap digunakan.")
                    return
                self.after(0, self._append, f"Mengunduh {model}...")
                pulled = subprocess.run([executable, "pull", model], capture_output=True, text=True, errors="replace")
                if pulled.returncode == 0:
                    self.after(0, self._brain_model_ready, f"Model {model} siap digunakan.")
                else:
                    detail = (pulled.stderr or pulled.stdout).strip()[-400:]
                    self.after(0, self._brain_model_ready, f"Gagal mengunduh {model}: {detail}")
            except Exception as exc:
                self.after(0, self._brain_model_ready, f"Gagal memeriksa {model}: {exc}")

        threading.Thread(target=ensure_model, daemon=True).start()

    def _brain_model_ready(self, message):
        self.brain_loading = False
        for radio in self.brain_radios:
            radio.configure(state="disabled" if self.busy else "normal")
        self.content_button.configure(state="disabled" if self.busy else "normal")
        self._append(message)

    def _save(self):
        self.config_data.update({
            "profile": self.profile.get(),
            "brain_model": self.brain_model.get(),
            "visual_style": self.visual_style.get(),
            "motion_mode": self.motion_mode.get(),
            "output_root": self.output_root.get().strip(),
            "tts_backend": self.tts_backend.get(),
            "voice_profile": self.voice_profile.get().strip(),
            "tts_model": self.tts_model.get().strip(),
            "tts_base_url": self.tts_base_url.get().strip(),
        })
        save_config(self.config_data)
        self.status.set("Pengaturan tersimpan")

    def _choose_output(self):
        path = filedialog.askdirectory(initialdir=self.output_root.get() or str(DEFAULT_OUTPUT))
        if path:
            self.output_root.set(path)
            self._save()

    def _choose_image_path(self):
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")], initialfile="gambar.png")
        if path:
            self.image_path.set(path)

    def _choose_video_source(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.webp")])
        if path:
            self.video_source.set(path)
            self.video_dest.set(str(Path(path).with_suffix(".mp4")))

    def _choose_video_dest(self):
        path = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("MP4", "*.mp4")], initialfile="video_ai.mp4")
        if path:
            self.video_dest.set(path)

    def _choose_upscale_source(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.webp")])
        if path:
            self.upscale_source.set(path)

    def _open_output(self):
        path = Path(self.output_root.get()).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)

    def _append(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "
")
        self.log.see("end")
        self.log.configure(state="disabled")
        self.status.set(text[:120])

    def _start_content(self):
        topic = self.topic.get().strip()
        if not topic:
            messagebox.showinfo("Topic empty", "Please enter a topic first.")
            return
        if self.brain_loading or self.busy:
            return
        self._save()
        self._start_worker("content", topic)

    def _start_image(self):
        prompt = self.image_prompt.get().strip()
        if not prompt:
            messagebox.showinfo("Description empty", "Please enter an image description.")
            return
        if self.busy:
            return
        self._save()
        self._start_worker("image", prompt)

    def _start_video(self):
        src = self.video_source.get().strip()
        if not src:
            messagebox.showinfo("No image", "Please choose a source image first.")
            return
        if self.busy:
            return
        self._start_worker("video", src)

    def _start_upscale(self):
        src = self.upscale_source.get().strip()
        if not src:
            messagebox.showinfo("No image", "Please choose an image to upscale.")
            return
        if self.busy:
            return
        self._start_worker("upscale", src)

    def _start_worker(self, kind, value):
        self.busy = True
        self.content_button.configure(state="disabled")
        self.status.set("Processing…")
        config = dict(self.config_data)
        output_root = self.output_root.get()
        image_path = self.image_path.get()
        image_aspect = self.image_aspect.get()
        image_style = self.image_style.get()
        profile = self.profile.get()
        video_seconds = self.video_seconds.get()
        video_dest = self.video_dest.get()

        def work():
            try:
                cb = lambda message: self.after(0, self._append, message)
                if kind == "content":
                    result = run_pipeline(value, output_root, config, callback=cb)
                elif kind == "image":
                    result = generate_single_image(value, image_path, profile=profile, arah=image_aspect, visual_style=image_style, callback=cb)
                elif kind == "video":
                    result = animate_image_to_video(value, video_dest, seconds=video_seconds, callback=cb)
                else:
                    result = upscale_image_file(value, scale=2, callback=cb)
                self.after(0, self._append, f"Done: {result}")
                if os.path.exists(result):
                    os.startfile(result)
            except Exception as exc:
                self.after(0, self._append, f"Failed: {exc}")
                self.after(0, messagebox.showerror, "Process Failed", str(exc))
            finally:
                self.after(0, self._finished)

        threading.Thread(target=work, daemon=True).start()

    def _finished(self):
        self.busy = False
        self.content_button.configure(state="disabled" if self.brain_loading else "normal")
        for radio in self.brain_radios:
            radio.configure(state="disabled" if self.brain_loading else "normal")


def main():
    StudioApp().mainloop()


if __name__ == "__main__":
    main()
