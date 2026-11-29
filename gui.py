import os
os.environ["PATH"] = r"C:\AudioSep\python;C:\AudioSep\python\Scripts;" + os.environ.get("PATH", "")
import re
import json
import glob
import time
import ctypes
import threading
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

try:
    import tksvg
except ImportError:
    tksvg = None

APP_DIR = r"C:\AudioSep"
LOGO_PATH = os.path.join(APP_DIR, "logo.svg")
ICON_PATH = os.path.join(APP_DIR, "icon.ico")
DEFAULT_MODEL_DIR = r"C:\Users\Swear\Documents\Ultimate Vocal Remover\models\MDX_Net_Models"

MULTI_STEM_PRESETS = [
    ("[4 Stem: Voce/Batteria/Basso/Altro] htdemucs_ft.yaml", "htdemucs_ft.yaml"),
    ("[6 Stem: +Chitarra/Piano] htdemucs_6s.yaml", "htdemucs_6s.yaml"),
    ("[6 Stem: BS-RoFormer SW] BS-Roformer-SW.ckpt", "BS-Roformer-SW.ckpt"),
]

BG = "#121214"
CARD = "#1e1e22"
INPUT_BG = "#27272c"
FG = "#f4f4f5"
MUTED = "#a1a1aa"
ACCENT = "#10b981"
DANGER = "#ef4444"
BLUE = "#3b82f6"

def _inline_svg_styles(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        svg = f.read()
    rules = {}
    for block in re.findall(r"<style[^>]*>(.*?)</style>", svg, flags=re.S | re.I):
        for sel_str, body in re.findall(r"([^{]+)\{([^}]+)\}", block):
            props = [p.strip() for p in body.split(";") if ":" in p]
            for sel in sel_str.split(","):
                sel = sel.strip()
                if sel.startswith("."):
                    rules.setdefault(sel[1:], []).extend(props)
    if not rules:
        return svg
    def repl_tag(m):
        tag = m.group(0)
        cm = re.search(r'\bclass=["\']([^"\']+)["\']', tag)
        if not cm:
            return tag
        extra = []
        for c in cm.group(1).split():
            extra.extend(rules.get(c, []))
        if not extra:
            return tag
        style_str = ";".join(extra)
        if re.search(r'\bstyle=["\']', tag):
            return re.sub(r'(\bstyle=["\'])', r'\1' + style_str + ';', tag, count=1)
        return tag[:-2] + f' style="{style_str}"/>' if tag.endswith("/>") else tag[:-1] + f' style="{style_str}">'
    svg = re.sub(r"<style[^>]*>.*?</style>", "", svg, flags=re.S | re.I)
    return re.sub(r"<[a-zA-Z][^>]*\bclass=[^>]*>", repl_tag, svg)

class ToolTip:
    def __init__(self, widget, text_fn):
        self.widget = widget
        self.text_fn = text_fn
        self.tw = None
        widget.bind("<Enter>", self.show, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def show(self, event=None):
        text = self.text_fn()
        if not text:
            return
        self.hide()
        x = self.widget.winfo_rootx() + 16
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tw = tk.Toplevel(self.widget)
        self.tw.wm_overrideredirect(True)
        self.tw.wm_attributes("-topmost", True)
        self.tw.wm_geometry(f"+{x}+{y}")
        lbl = tk.Label(
            self.tw,
            text=text,
            bg="#27272c",
            fg="#f4f4f5",
            relief="solid",
            bd=1,
            padx=8,
            pady=4,
            font=("Segoe UI", 9)
        )
        lbl.pack()

    def hide(self, event=None):
        if self.tw is not None:
            try:
                self.tw.destroy()
            except Exception:
                pass
            self.tw = None

def _load_presets():
    best = {}
    bp = os.path.join(APP_DIR, "best_models.json")
    if os.path.isfile(bp):
        try:
            with open(bp, "r", encoding="utf-8") as f:
                best = json.load(f)
        except Exception:
            best = {}
    return [
        ("VOCE + STRUMENTALE (MelBand RoFormer)", "vocals_mel_band_roformer.ckpt", None),
        ("TUTTI GLI STRUMENTI - Qualita Massima (Uno alla volta)", "__SEQ_ALL__", None),
        ("BASSO (Top SDR)", best.get("bass", "BS-Roformer-SW.ckpt"), None),
        ("BATTERIA (Top SDR)", best.get("drums", "BS-Roformer-SW.ckpt"), None),
        ("CHITARRA (Top SDR)", best.get("guitar", "BS-Roformer-SW.ckpt"), None),
        ("PIANO (Top SDR)", best.get("piano", "BS-Roformer-SW.ckpt"), None),
        ("TUTTI GLI STRUMENTI - 6 Stem (BS-RoFormer SW)", "BS-Roformer-SW.ckpt", None),
        ("TUTTI GLI STRUMENTI - 4 Stem (Demucs v4 Fine-Tuned)", "htdemucs_ft.yaml", None),
    ]

class AudioSepGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Audio Separator - RX 6600 DirectML")
        self.root.geometry("840x730")
        self.root.minsize(740, 580)
        self.root.configure(bg=BG)

        self.audio_path = tk.StringVar()
        self.model_dir = tk.StringVar(value=DEFAULT_MODEL_DIR if os.path.isdir(DEFAULT_MODEL_DIR) else APP_DIR)
        self.model_file = tk.StringVar()
        self.output_dir = tk.StringVar(value=r"C:\AudioSep\output")
        self.output_fmt = tk.StringVar(value="FLAC")
        self.seg_size = tk.StringVar(value="Default")
        self.overlap = tk.StringVar(value="4")
        self.use_dml = tk.BooleanVar(value=True)
        self.force_dml_mdxc = tk.BooleanVar(value=False)
        self.locales = {}
        lp = os.path.join(APP_DIR, "locales.json")
        if os.path.isfile(lp):
            try:
                with open(lp, "r", encoding="utf-8") as f:
                    self.locales = json.load(f)
            except Exception:
                self.locales = {}
        self.lang_code = "it"
        sp = os.path.join(APP_DIR, "settings.json")
        if os.path.isfile(sp):
            try:
                with open(sp, "r", encoding="utf-8") as f:
                    self.lang_code = json.load(f).get("lang", "it")
            except Exception:
                pass
        if self.lang_code not in self.locales:
            self.lang_code = "it"
        self.lang_var = tk.StringVar(value=self.locales.get(self.lang_code, {}).get("name", "Italiano"))
        self.ui_refs = {}
        self.status_text = tk.StringVar(value=self.t("ready", "Pronto"))
        self.process = None
        self.stop_requested = False
        self.pbar_indeterminate = False
        self.stem_bars = {}
        self.model_map = {}
        self.logo_img = None
        self.last_logo_h = 40
        self._resize_job = None

        self._setup_style()
        self._build_ui()
        self.refresh_models()

    def t(self, key, default=""):
        return self.locales.get(self.lang_code, {}).get(key, default)

    def _on_lang_change(self, event=None):
        chosen = self.lang_var.get()
        for code, data in self.locales.items():
            if data.get("name") == chosen:
                self.lang_code = code
                break
        try:
            with open(os.path.join(APP_DIR, "settings.json"), "w", encoding="utf-8") as f:
                json.dump({"lang": self.lang_code}, f)
        except Exception:
            pass
        for key, widget in self.ui_refs.items():
            widget.config(text=self.t(key, widget.cget("text")))
        self.status_text.set(self.t("ready", "Pronto"))

    def _setup_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground=INPUT_BG, background=CARD, foreground=FG, arrowcolor=FG, bordercolor="#3f3f46", lightcolor=CARD, darkcolor=CARD)
        style.map("TCombobox", fieldbackground=[("readonly", INPUT_BG)], foreground=[("readonly", FG)], selectbackground=[("readonly", BLUE)], selectforeground=[("readonly", FG)])
        style.configure("Dark.Horizontal.TProgressbar", troughcolor=INPUT_BG, background=ACCENT, bordercolor=CARD, lightcolor=ACCENT, darkcolor=ACCENT, thickness=10)
        self.root.option_add("*TCombobox*Listbox.background", INPUT_BG)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", BLUE)
        self.root.option_add("*TCombobox*Listbox.selectForeground", FG)

    def _make_btn(self, parent, text, cmd, bg="#3f3f46", fg=FG, bold=False, width=None):
        font = ("Segoe UI", 9, "bold") if bold else ("Segoe UI", 9)
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=BLUE, activeforeground=FG, relief="flat", bd=0, padx=12, pady=6, cursor="hand2", font=font, width=width)

    def _build_ui(self):
        container = tk.Frame(self.root, bg=BG)
        container.pack(fill="both", expand=True, padx=16, pady=14)

        hdr = tk.Frame(container, bg=BG)
        hdr.pack(fill="x", pady=(0, 10))
        if tksvg is not None and os.path.isfile(LOGO_PATH):
            try:
                self.logo_img = tksvg.SvgImage(data=_inline_svg_styles(LOGO_PATH), scaletoheight=self.last_logo_h)
                self.logo_label = tk.Label(hdr, image=self.logo_img, bg=BG, anchor="w")
                self.logo_label.pack(side="left")
                self.root.bind("<Configure>", self._on_resize)
            except Exception:
                tk.Label(hdr, text="AUDIO SEPARATOR  |  LOCALE", bg=BG, fg=FG, font=("Segoe UI", 13, "bold"), anchor="w").pack(side="left")
        else:
            tk.Label(hdr, text="AUDIO SEPARATOR  |  LOCALE", bg=BG, fg=FG, font=("Segoe UI", 13, "bold"), anchor="w").pack(side="left")

        lang_names = [v.get("name", k) for k, v in self.locales.items()]
        if lang_names:
            lc = ttk.Combobox(hdr, textvariable=self.lang_var, values=lang_names, width=12, state="readonly", font=("Segoe UI", 9))
            lc.pack(side="right", padx=(8, 0))
            lc.bind("<<ComboboxSelected>>", self._on_lang_change)

        card = tk.Frame(container, bg=CARD, padx=14, pady=12)
        card.pack(fill="x", pady=(0, 10))

        def add_row(label_text, var, btn_text, btn_cmd, is_combo=False):
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x", pady=5)
            tk.Label(row, text=label_text, bg=CARD, fg=MUTED, font=("Segoe UI", 9), width=15, anchor="w").pack(side="left")
            if is_combo:
                widget = ttk.Combobox(row, textvariable=var, state="readonly", font=("Segoe UI", 9))
                widget.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=3)
            else:
                widget = tk.Entry(row, textvariable=var, bg=INPUT_BG, fg=FG, insertbackground=FG, relief="flat", bd=5, font=("Segoe UI", 9))
                widget.pack(side="left", fill="x", expand=True, padx=(0, 8))
            self._make_btn(row, btn_text, btn_cmd).pack(side="left")
            return widget

        add_row("File Audio", self.audio_path, "Sfoglia", self.pick_audio)
        add_row("Cartella Modelli", self.model_dir, "Cambia", self.pick_model_dir)
        self.model_combo = add_row("Modello", self.model_file, "Aggiorna", self.refresh_models, is_combo=True)
        self.model_tooltip = ToolTip(self.model_combo, self._get_model_tooltip)
        self.model_combo.bind("<<ComboboxSelected>>", lambda e: self._build_stem_bars())
        add_row("Cartella Output", self.output_dir, "Sfoglia", self.pick_output_dir)

        opt1 = tk.Frame(card, bg=CARD)
        opt1.pack(fill="x", pady=(8, 2))
        tk.Label(opt1, text="Qualita / Output", bg=CARD, fg=MUTED, font=("Segoe UI", 9), width=15, anchor="w").pack(side="left")
        ttk.Combobox(opt1, textvariable=self.output_fmt, values=["FLAC", "WAV", "MP3"], width=7, state="readonly", font=("Segoe UI", 9)).pack(side="left", padx=(0, 14))
        tk.Label(opt1, text="Segment:", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 6))
        ttk.Combobox(opt1, textvariable=self.seg_size, values=["Default", "128", "64"], width=8, state="readonly", font=("Segoe UI", 9)).pack(side="left", padx=(0, 14))
        tk.Label(opt1, text="Overlap:", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 6))
        ttk.Combobox(opt1, textvariable=self.overlap, values=["2", "4", "8"], width=5, state="readonly", font=("Segoe UI", 9)).pack(side="left")

        opt2 = tk.Frame(card, bg=CARD)
        opt2.pack(fill="x", pady=(4, 2))
        tk.Label(opt2, text="Hardware", bg=CARD, fg=MUTED, font=("Segoe UI", 9), width=15, anchor="w").pack(side="left")
        tk.Checkbutton(opt2, text="GPU DirectML", variable=self.use_dml, bg=CARD, fg=FG, selectcolor=INPUT_BG, activebackground=CARD, activeforeground=FG, font=("Segoe UI", 9)).pack(side="left", padx=(0, 16))
        tk.Checkbutton(opt2, text="Forza DirectML su RoFormer (togli per CPU 9900X + Segment Default)", variable=self.force_dml_mdxc, bg=CARD, fg=FG, selectcolor=INPUT_BG, activebackground=CARD, activeforeground=FG, font=("Segoe UI", 9)).pack(side="left")

        actions = tk.Frame(container, bg=BG)
        actions.pack(fill="x", pady=(0, 10))
        self.btn_start = self._make_btn(actions, self.t("start", "AVVIA SEPARAZIONE"), self.start_separation, bg=ACCENT, bold=True)
        self.ui_refs["start"] = self.btn_start
        self.btn_start.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=4)
        self.btn_stop = self._make_btn(actions, self.t("stop", "STOP"), self.stop_separation, bg=DANGER, bold=True, width=10)
        self.ui_refs["stop"] = self.btn_stop
        self.btn_stop.config(state="disabled")
        self.btn_stop.pack(side="left", padx=(0, 8), ipady=4)
        self._make_btn(actions, "Copia Log", self.copy_log, bg="#27272c", width=10).pack(side="left", padx=(0, 8), ipady=4)
        self._make_btn(actions, "Apri Output", self.open_output_dir, bg="#27272c", width=12).pack(side="left", ipady=4)

        prog_frame = tk.Frame(container, bg=CARD, padx=12, pady=10)
        prog_frame.pack(fill="x", pady=(0, 10))
        tk.Label(prog_frame, textvariable=self.status_text, bg=CARD, fg=FG, font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x", pady=(0, 6))
        self.stems_container = tk.Frame(prog_frame, bg=CARD)
        self.stems_container.pack(fill="x")

        self.log_box = scrolledtext.ScrolledText(container, height=13, bg="#09090b", fg="#d4d4d8", insertbackground=FG, relief="flat", bd=8, font=("Consolas", 9))
        self.log_box.pack(fill="both", expand=True)
    def _on_resize(self, event):
        if event.widget is not self.root or self.logo_img is None:
            return
        target_h = max(32, min(72, int(event.width * 0.048)))
        if target_h != self.last_logo_h:
            if self._resize_job is not None:
                self.root.after_cancel(self._resize_job)
            self._resize_job = self.root.after(80, lambda h=target_h: self._apply_logo_scale(h))

    def _apply_logo_scale(self, height):
        self._resize_job = None
        if self.logo_img is None:
            return
        try:
            self.last_logo_h = height
            self.logo_img.configure(scaletoheight=height)
        except Exception:
            pass

    def log(self, text):
        self.log_box.insert(tk.END, text)
        self.log_box.see(tk.END)

    def _get_stems_for_selection(self):
        sel = self.model_file.get().strip().upper()
        if "UNO ALLA VOLTA" in sel:
            return [("vocals", "Voce + Strum."), ("bass", "Basso"), ("drums", "Batteria"), ("guitar", "Chitarra"), ("piano", "Piano")]
        if "VOCE + STRUMENTALE" in sel:
            return [("vocals", "Voce"), ("instrumental", "Strumentale")]
        if "6 STEM" in sel:
            return [
                ("vocals", "Voce"),
                ("drums", "Batteria"),
                ("bass", "Basso"),
                ("guitar", "Chitarra"),
                ("piano", "Piano"),
                ("other", "Altro"),
            ]
        if "4 STEM" in sel:
            return [
                ("vocals", "Voce"),
                ("drums", "Batteria"),
                ("bass", "Basso"),
                ("other", "Altro"),
            ]
        if sel.startswith("BASSO"):
            return [("bass", "Basso")]
        if sel.startswith("BATTERIA"):
            return [("drums", "Batteria")]
        if sel.startswith("CHITARRA"):
            return [("guitar", "Chitarra")]
        if sel.startswith("PIANO"):
            return [("piano", "Piano")]
        return [("main", "Elaborazione")]

    def _build_stem_bars(self):
        for w in self.stems_container.winfo_children():
            w.destroy()
        self.stem_bars = {}
        self.pbar_indeterminate = False
        for key, label in self._get_stems_for_selection():
            row = tk.Frame(self.stems_container, bg=CARD)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold"), width=13, anchor="w").pack(side="left")
            pb = ttk.Progressbar(row, style="Dark.Horizontal.TProgressbar", mode="determinate", maximum=100, value=0)
            pb.pack(side="left", fill="x", expand=True, padx=(4, 8))
            pct_var = tk.StringVar(value="0%")
            tk.Label(row, textvariable=pct_var, bg=CARD, fg=FG, font=("Consolas", 8), width=5, anchor="e").pack(side="left")
            self.stem_bars[key] = (pb, pct_var)

    def set_progress(self, value=None, status=None, indeterminate=False):
        if status is not None:
            self.status_text.set(status)
        for pb, pct_var in self.stem_bars.values():
            if indeterminate:
                if not self.pbar_indeterminate:
                    pb.config(mode="indeterminate")
                    pb.start(12)
                pct_var.set("...")
            else:
                if self.pbar_indeterminate:
                    pb.stop()
                    pb.config(mode="determinate")
                if value is not None:
                    pb["value"] = value
                    pct_var.set(f"{int(value)}%")
        self.pbar_indeterminate = indeterminate

    def set_single_stem_progress(self, key, value=None, status=None, indeterminate=False):
        if status is not None:
            self.status_text.set(status)
        if key not in self.stem_bars:
            return
        pb, pct_var = self.stem_bars[key]
        if indeterminate:
            pb.config(mode="indeterminate")
            pb.start(12)
            pct_var.set("...")
        else:
            pb.stop()
            pb.config(mode="determinate")
            if value is not None:
                pb["value"] = value
                pct_var.set(f"{int(value)}%")

    def set_stem_done(self, stem_raw):
        name = stem_raw.strip().lower()
        target_key = None
        if "vocal" in name:
            target_key = "vocals"
        elif "instr" in name or ("other" in name and "instrumental" in self.stem_bars):
            target_key = "instrumental"
        elif "drum" in name:
            target_key = "drums"
        elif "bass" in name:
            target_key = "bass"
        elif "guitar" in name:
            target_key = "guitar"
        elif "piano" in name:
            target_key = "piano"
        elif "other" in name:
            target_key = "other"
        if target_key and target_key in self.stem_bars:
            pb, pct_var = self.stem_bars[target_key]
            if self.pbar_indeterminate:
                pb.stop()
                pb.config(mode="determinate")
            pb["value"] = 100
            pct_var.set("100%")

    def pick_audio(self):
        path = filedialog.askopenfilename(title="Seleziona file audio", filetypes=[("Audio", "*.flac *.wav *.mp3 *.m4a *.ogg"), ("Tutti i file", "*.*")])
        if path:
            self.audio_path.set(path)

    def pick_model_dir(self):
        path = filedialog.askdirectory(title="Seleziona cartella modelli")
        if path:
            self.model_dir.set(path)
            self.refresh_models()

    def pick_output_dir(self):
        path = filedialog.askdirectory(title="Seleziona cartella output")
        if path:
            self.output_dir.set(path)

    def copy_log(self):
        text = self.log_box.get("1.0", tk.END).strip()
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        self.status_text.set("Log copiato negli appunti")

    def open_output_dir(self):
        outdir = self.output_dir.get().strip()
        os.makedirs(outdir, exist_ok=True)
        os.startfile(outdir)

    def _get_model_tooltip(self):
        sel = self.model_file.get().strip()
        if sel in self.model_map:
            fname, _, stem = self.model_map[sel]
            if fname == "__SEQ_ALL__":
                return "Coda sequenziale: esegue i 5 modelli Top SDR uno alla volta (file pronti appena finiscono)"
            if stem:
                return f"Modello: {fname}  |  Stem: {stem}"
            return f"Modello: {fname}"
        return ""

    def refresh_models(self):
        mdir = self.model_dir.get()
        if os.path.isdir(mdir):
            uvr_mel = os.path.join(mdir, "MelBandRoformer.ckpt")
            sep_mel = os.path.join(mdir, "vocals_mel_band_roformer.ckpt")
            if os.path.isfile(uvr_mel) and not os.path.exists(sep_mel):
                try:
                    os.link(uvr_mel, sep_mel)
                except OSError:
                    pass

        found_files = {}
        if os.path.isdir(mdir):
            parent_dir = os.path.dirname(mdir)
            skip_dirs = {"model_data", "mdx_c_configs", "vr_configs"}
            for root_d, dirs, fnames in os.walk(parent_dir):
                dirs[:] = [d for d in dirs if d.lower() not in skip_dirs]
                for fname in sorted(fnames):
                    if fname.lower().endswith((".yaml", ".ckpt", ".onnx", ".pth", ".th")):
                        found_files.setdefault(fname, root_d)

        self.model_map = {}
        labels = []
        used_files = set()

        for label, fname, stem in _load_presets():
            target_dir = found_files.get(fname, mdir)
            self.model_map[label] = (fname, target_dir, stem)
            labels.append(label)
            used_files.add(fname)

        for fname in sorted(found_files.keys()):
            if fname not in used_files and fname != "MelBandRoformer.ckpt":
                tag = os.path.basename(found_files[fname])
                lbl = f"Altro [{tag}] - {os.path.splitext(fname)[0]}"
                self.model_map[lbl] = (fname, found_files[fname], None)
                labels.append(lbl)

        self.model_combo["values"] = labels
        if labels:
            self.model_file.set(labels[0])
        else:
            self.model_file.set("")
        self._build_stem_bars()

    def start_separation(self):
        audio = self.audio_path.get().strip()
        selected = self.model_file.get().strip()
        outdir = self.output_dir.get().strip()

        if not audio or not os.path.isfile(audio):
            messagebox.showerror("Errore", "Seleziona un file audio valido.")
            return
        if not selected or selected not in self.model_map:
            messagebox.showerror("Errore", "Seleziona un modello dalla lista.")
            return

        model_filename, target_mdir, single_stem = self.model_map[selected]
        os.makedirs(outdir, exist_ok=True)
        self.log_box.delete("1.0", tk.END)
        self.btn_start.config(state="disabled", bg="#27272c")
        self.btn_stop.config(state="normal")
        self._build_stem_bars()
        self.set_progress(status="Caricamento modello in memoria...", indeterminate=True)

        cmd = [
            "audio-separator",
            audio,
            "--model_file_dir", target_mdir,
            "--model_filename", model_filename,
            "--output_dir", outdir,
            "--output_format", self.output_fmt.get(),
            "--mdxc_overlap", self.overlap.get(),
        ]
        if self.use_dml.get():
            cmd.append("--use_directml")
        if self.seg_size.get() != "Default":
            cmd.extend(["--mdxc_override_model_segment_size", "--mdxc_segment_size", self.seg_size.get()])
        if single_stem:
            cmd.extend(["--single_stem", single_stem])

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        if self.force_dml_mdxc.get():
            env["AUDIO_SEPARATOR_FORCE_DML_MDXC"] = "1"
        else:
            env.pop("AUDIO_SEPARATOR_FORCE_DML_MDXC", None)

        self.stop_requested = False
        if model_filename == "__SEQ_ALL__":
            queue_keys = [
                ("vocals", "VOCE + STRUMENTALE (MelBand RoFormer)"),
                ("bass", "BASSO (Top SDR)"),
                ("drums", "BATTERIA (Top SDR)"),
                ("guitar", "CHITARRA (Top SDR)"),
                ("piano", "PIANO (Top SDR)"),
            ]
            queue = []
            for skey, plabel in queue_keys:
                if plabel in self.model_map:
                    mf, td, ss = self.model_map[plabel]
                    queue.append((skey, plabel, mf, td, ss))
            self._build_stem_bars()
            self.log(f">>> Avvio coda sequenziale ({len(queue)} modelli): {os.path.basename(audio)}\n\n")
            threading.Thread(target=self._run_sequential_queue, args=(queue, audio, outdir, env), daemon=True).start()
            return

        start_time = time.time()
        self.log(f">>> Avvio: {os.path.basename(audio)}  |  Modello: {model_filename}  |  Segment: {self.seg_size.get()}  |  Overlap: {self.overlap.get()}\n\n")
        threading.Thread(target=self._run_process, args=(cmd, env, audio, outdir, start_time), daemon=True).start()

    def _rename_other_to_instrumental(self, audio, outdir, start_time):
        base = os.path.splitext(os.path.basename(audio))[0]
        new_files = []
        for entry in os.listdir(outdir):
            full = os.path.join(outdir, entry)
            if os.path.isfile(full) and entry.startswith(base) and os.path.getmtime(full) >= start_time - 2:
                new_files.append(full)
        if len(new_files) == 2:
            vocals = [f for f in new_files if "(Vocals)" in os.path.basename(f)]
            others = [f for f in new_files if "(Other)" in os.path.basename(f)]
            if len(vocals) == 1 and len(others) == 1:
                old_path = others[0]
                new_path = os.path.join(outdir, os.path.basename(old_path).replace("(Other)", "(Instrumental)"))
                try:
                    os.replace(old_path, new_path)
                    self.root.after(0, self.log, f">>> Rinominato: {os.path.basename(new_path)}\n")
                except OSError:
                    pass

    def _run_sequential_queue(self, queue, audio, outdir, env):
        pct_re = re.compile(r"(\d{1,3})%\|")
        try:
            for idx, (skey, plabel, mf, td, ss) in enumerate(queue, 1):
                if self.stop_requested:
                    break
                step_start = time.time()
                self.root.after(0, self.set_single_stem_progress, skey, None, f"[{idx}/{len(queue)}] Caricamento {plabel}...", True)
                self.root.after(0, self.log, f"\n=== [{idx}/{len(queue)}] {plabel} ({mf}) ===\n")

                cmd = [
                    "audio-separator",
                    audio,
                    "--model_file_dir", td,
                    "--model_filename", mf,
                    "--output_dir", outdir,
                    "--output_format", self.output_fmt.get(),
                    "--mdxc_overlap", self.overlap.get(),
                ]
                if self.use_dml.get():
                    cmd.append("--use_directml")
                if self.seg_size.get() != "Default":
                    cmd.extend(["--mdxc_override_model_segment_size", "--mdxc_segment_size", self.seg_size.get()])
                if ss:
                    cmd.extend(["--single_stem", ss])

                self.process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    env=env,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                for line in self.process.stdout:
                    m = pct_re.search(line)
                    if m:
                        pct = min(99, int(m.group(1)))
                        self.root.after(0, self.set_single_stem_progress, skey, pct, f"[{idx}/{len(queue)}] {plabel}: {pct}%", False)
                    else:
                        self.root.after(0, self.log, line)

                code = self.process.wait()
                self.process = None
                if self.stop_requested:
                    break
                if code == 0:
                    if skey == "vocals":
                        self._rename_other_to_instrumental(audio, outdir, step_start)
                    self.root.after(0, self.set_single_stem_progress, skey, 100, f"[{idx}/{len(queue)}] {plabel} pronto!", False)
                    self.root.after(0, self.log, f">>> {plabel} salvato e pronto in output.\n")
                else:
                    self.root.after(0, self.set_single_stem_progress, skey, 0, f"Errore su {plabel} (codice {code})", False)
                    self.root.after(0, self.log, f">>> ERRORE su {plabel} (codice {code})\n")

            if not self.stop_requested:
                self.root.after(0, self.status_text.set, "Tutti gli stem completati (100%)")
                self.root.after(0, self.log, "\n>>> CODA COMPLETATA.\n")
        except Exception as e:
            self.root.after(0, self.status_text.set, "Errore di esecuzione")
            self.root.after(0, self.log, f"\n>>> ERRORE: {e}\n")
        finally:
            self.process = None
            self.root.after(0, lambda: self.btn_start.config(state="normal", bg=ACCENT))
            self.root.after(0, lambda: self.btn_stop.config(state="disabled"))

    def _run_process(self, cmd, env, audio, outdir, start_time):
        pct_re = re.compile(r"(\d{1,3})%\|")
        save_re = re.compile(r"saving\s+([a-zA-Z0-9_\-\s]+?)\s+stem", re.IGNORECASE)
        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            for line in self.process.stdout:
                m = pct_re.search(line)
                if m:
                    pct = min(95, int(int(m.group(1)) * 0.95))
                    self.root.after(0, self.set_progress, pct, f"Separazione in corso... {m.group(1)}%", False)
                else:
                    sm = save_re.search(line)
                    if sm:
                        self.root.after(0, self.set_stem_done, sm.group(1))
                    self.root.after(0, self.log, line)
            code = self.process.wait()
            if code == 0:
                self._rename_other_to_instrumental(audio, outdir, start_time)
                self.root.after(0, self.set_progress, 100, "Completato con successo (100%)", False)
                self.root.after(0, self.log, "\n>>> SEPARAZIONE COMPLETATA.\n")
            else:
                self.root.after(0, self.set_progress, 0, f"Terminato con errore (codice {code})", False)
                self.root.after(0, self.log, f"\n>>> ERRORE (codice uscita: {code})\n")
        except Exception as e:
            self.root.after(0, self.set_progress, 0, "Errore di esecuzione", False)
            self.root.after(0, self.log, f"\n>>> ERRORE: {e}\n")
        finally:
            self.process = None
            self.root.after(0, lambda: self.btn_start.config(state="normal", bg=ACCENT))
            self.root.after(0, lambda: self.btn_stop.config(state="disabled"))

    def stop_separation(self):
        self.stop_requested = True
        if self.process:
            self.process.terminate()
            self.set_progress(0, "Interrotto dall'utente", False)
            self.log("\n>>> Processo interrotto.\n")

if __name__ == "__main__":
    try:
        pass
    except Exception:
        pass
    root = tk.Tk()
    if os.path.isfile(ICON_PATH):
        try:
            root.iconbitmap(ICON_PATH)
        except Exception:
            pass
    AudioSepGUI(root)
    root.mainloop()
