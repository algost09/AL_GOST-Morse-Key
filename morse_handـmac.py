import tkinter as tk
import time, subprocess, wave, math, struct, threading, os, random, queue

try:
    from PIL import Image, ImageTk, ImageEnhance, ImageDraw
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

MORSE_DICT = {
    '.-': 'A', '-...': 'B', '-.-.': 'C', '-..': 'D', '.': 'E',
    '..-.': 'F', '--.': 'G', '....': 'H', '..': 'I', '.---': 'J',
    '-.-': 'K', '.-..': 'L', '--': 'M', '-.': 'N', '---': 'O',
    '.--.': 'P', '--.-': 'Q', '.-.': 'R', '...': 'S', '-': 'T',
    '..-': 'U', '...-': 'V', '.--': 'W', '-..-': 'X', '-.--': 'Y',
    '--..': 'Z', '-----': '0', '.----': '1', '..---': '2', '...--': '3',
    '....-': '4', '.....': '5', '-....': '6', '--...': '7', '---..': '8',
    '----.': '9',
    '.-.-.-': '.', '--..--': ',', '..--..': '?', '.----.': "'",
    '-.-.--': '!', '-..-.': '/', '-.--.': '(', '-.--.-': ')',
    '.-...': '&', '---...': ':', '-.-.-.': ';', '-...-': '=',
    '.-.-.': '+', '-....-': '-', '..--.-': '_', '.-..-.': '"',
    '...-..-': '$', '.--.-.': '@'
}
TEXT_TO_MORSE = {v: k for k, v in MORSE_DICT.items()}

DASH_T, LETTER_P = 0.12, 0.26

LANG = {
    "ar": {
        "title": "AL_GOST | مفتاح شفرة مورس فائق السرعة (macOS)",
        "sub": "ITU-R M.1677-1  •  ضغطة سريعة = ( • )   |   ضغطة خفيفة = ( ▬ )",
        "btn": "English",
        "idle": "اضغط على [ SPACE ] للكتابة الفورية (0ms)\n\nضغطة سريعة = نقطة ( • )   |   ضغطة خفيفة = شرطة ( ▬ )",
        "dot": "نقطة ( • )", "dash": "شرطة ( ▬ ) جاهزة!",
        "undo": "حذف (Backspace)", "clear": "مسح الكل (C)",
        "play": "عزف مورس (S)", "guide": "دليل ITU-R M.1677-1 (حروف + أرقام + رموز)",
        "speed": "سرعة الإرسال:"
    },
    "en": {
        "title": "AL_GOST | Zero-Latency Morse Key (macOS)",
        "sub": "ITU-R M.1677-1  •  Quick Tap = ( • )   |   Light Hold = ( ▬ )",
        "btn": "عربي",
        "idle": "Press [ SPACE ] for zero-latency typing (0ms)\n\nQuick Tap = Dot ( • )   |   Light Hold = Dash ( ▬ )",
        "dot": "Dot ( • )", "dash": "Dash ( ▬ ) Ready!",
        "undo": "Undo (Backspace)", "clear": "Clear All (C)",
        "play": "Play Audio (S)", "guide": "ITU-R M.1677-1 Guide (All Symbols)",
        "speed": "Send Delay:"
    }
}

def make_tiktok_cw_wav(fn, dur, freq=840, vol=24500, sr=44100):
    tail = 0.045 if vol > 0 else 0.0
    n_tone = int(sr * dur)
    n_total = int(sr * (dur + tail))
    fade = int(sr * 0.004)
    click_len = int(sr * 0.005)
    random.seed(42)
    with wave.open(fn, 'w') as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        for i in range(n_total):
            t = i / sr
            if i < n_tone:
                if i < fade: env = i / fade
                elif i > n_tone - fade: env = (n_tone - i) / fade
                else: env = 1.0
            else:
                decay = (i - n_tone) / max(1, (n_total - n_tone))
                env = 0.22 * ((1.0 - decay) ** 2.5)
            tone = math.sin(6.283185 * freq * t) + 0.12 * math.sin(6.283185 * (freq * 2) * t)
            click = 0.0
            if i < click_len:
                click = 0.35 * (1 - i / click_len) * math.sin(6.283185 * 2400 * t)
            elif 0 <= (i - (n_tone - click_len)) < click_len:
                pos = i - (n_tone - click_len)
                click = 0.25 * (1 - pos / click_len) * math.sin(6.283185 * 1900 * t)
            val = max(-32000, min(32000, int(vol * (env * tone + click))))
            wf.writeframesraw(struct.pack('<h', val))

DOT_W, DASH_W, WARM_W = "morse_tt_dit.wav", "morse_tt_dah.wav", "morse_tt_warm.wav"
make_tiktok_cw_wav(DOT_W, 0.055)
make_tiktok_cw_wav(DASH_W, 0.175)
make_tiktok_cw_wav(WARM_W, 0.01, vol=0)

# خيط صوتي مستقل تماماً عن الواجهة لمنع أي تأخير في أول حرف
audio_q = queue.Queue()
def audio_worker():
    subprocess.run(["afplay", WARM_W])
    while True:
        wav_file = audio_q.get()
        subprocess.Popen(["afplay", wav_file])

threading.Thread(target=audio_worker, daemon=True).start()
play_instant = lambda w: audio_q.put_nowait(w)

fmt = lambda c: " ".join(c).replace(".", "•").replace("-", "▬")

class MorseMacApp:
    def __init__(self, root):
        self.root = root
        self.root.title("AL_GOST - Zero-Latency Morse Key (macOS)")
        w, h = 1180, 650
        x = (root.winfo_screenwidth() - w) // 2
        y = (root.winfo_screenheight() - h) // 2
        root.geometry(f"{w}x{h}+{x}+{y}")
        root.minsize(1000, 560)
        root.configure(bg="#050807")

        self.lang, self.pressed, self.p_start, self.r_start = "ar", False, 0, 0
        self.rel_timer = None
        self.morse, self.text, self.letter_p = "", "", LETTER_P
        self.orig_img, self.bg_photo, self.last_size = None, None, (0, 0)
        self.glass_refs = {}

        self.canvas = tk.Canvas(self.root, bg="#050807", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.load_image()
        self.build_ui()
        self.root.bind("<Configure>", self.on_resize)
        self.root.focus_force()
        self.loop()

    def load_image(self):
        if not HAS_PIL: return
        base_dir = os.path.dirname(os.path.abspath(__file__))
        for f in os.listdir(base_dir):
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                img = Image.open(os.path.join(base_dir, f)).convert("RGBA")
                self.orig_img = ImageEnhance.Brightness(img).enhance(0.85)
                break

    def make_glass_panel(self, base_img, x1, y1, x2, y2, alpha=145, border="#00E676"):
        crop = base_img.crop((x1, y1, x2, y2)).convert("RGBA")
        overlay = Image.new("RGBA", crop.size, (8, 16, 12, alpha))
        glass = Image.alpha_composite(crop, overlay)
        draw = ImageDraw.Draw(glass)
        draw.rectangle([0, 0, glass.width - 1, glass.height - 1], outline=border, width=2)
        return ImageTk.PhotoImage(glass)
    def build_ui(self):
        t = LANG[self.lang]
        self.l_btn = tk.Button(self.root, text=t["btn"], command=self.toggle_lang, font=("Arial", 12, "bold"), bg="#00E676", fg="black", padx=14, pady=3, bd=0, takefocus=0)
        self.u_btn = tk.Button(self.root, text=t["undo"], command=self.undo, bg="#0F1F18", fg="black", font=("Arial", 11, "bold"), padx=12, pady=5, takefocus=0)
        self.c_btn = tk.Button(self.root, text=t["clear"], command=self.clear, bg="#0F1F18", fg="black", font=("Arial", 11, "bold"), padx=12, pady=5, takefocus=0)
        self.p_btn = tk.Button(self.root, text=t["play"], command=self.play_all, bg="#00E676", fg="black", font=("Arial", 11, "bold"), padx=14, pady=5, takefocus=0)
        self.scale = tk.Scale(self.root, from_=0.14, to=0.40, resolution=0.01, orient="horizontal", bg="#08100C", fg="#FFD600", highlightthickness=0, troughcolor="#152B21", command=lambda v: setattr(self, 'letter_p', float(v)), takefocus=0)
        self.scale.set(0.22)

        self.root.bind("<KeyPress-space>", self.sp_press)
        self.root.bind("<KeyRelease-space>", self.sp_release)
        self.root.bind("<Return>", self.instant_send)
        self.root.bind("<Right>", self.instant_send)
        self.root.bind("<BackSpace>", lambda e: self.undo())
        self.root.bind("c", lambda e: self.clear()); self.root.bind("C", lambda e: self.clear())
        self.root.bind("s", lambda e: self.play_all()); self.root.bind("S", lambda e: self.play_all())
        self.canvas.bind("<ButtonPress-1>", self.on_pad_click)
        self.canvas.bind("<ButtonRelease-1>", self.commit_up)

    def on_resize(self, e):
        if e.widget != self.root: return
        w, h = e.width, e.height
        if (w, h) == self.last_size or w < 100 or h < 100: return
        self.last_size = (w, h)
        self.redraw(w, h)

    def redraw(self, w=None, h=None):
        if not w: w, h = self.root.winfo_width(), self.root.winfo_height()
        self.canvas.delete("all")
        t = LANG[self.lang]
        base = None
        if self.orig_img and HAS_PIL:
            base = self.orig_img.resize((w, h), Image.Resampling.LANCZOS)
            self.bg_photo = ImageTk.PhotoImage(base)
            self.canvas.create_image(0, 0, anchor="nw", image=self.bg_photo)

        self.canvas.create_text(w * 0.46, h * 0.042, text=t["title"], fill="#00E676", font=("Arial", 20, "bold"))
        self.canvas.create_text(w * 0.46, h * 0.09, text=t["sub"], fill="#B9F6CA", font=("Arial", 11, "bold"))

        b1 = (int(w * 0.02), int(h * 0.13), int(w * 0.53), int(h * 0.33))
        b2 = (int(w * 0.02), int(h * 0.35), int(w * 0.53), int(h * 0.80))
        b3 = (int(w * 0.545), int(h * 0.13), int(w * 0.98), int(h * 0.96))
        self.pad_rect = b2

        if base:
            self.glass_refs["p1"] = self.make_glass_panel(base, *b1, alpha=145)
            self.glass_refs["p2"] = self.make_glass_panel(base, *b2, alpha=125)
            self.glass_refs["p3"] = self.make_glass_panel(base, *b3, alpha=155)
            self.canvas.create_image(b1[0], b1[1], anchor="nw", image=self.glass_refs["p1"])
            self.pad_img_id = self.canvas.create_image(b2[0], b2[1], anchor="nw", image=self.glass_refs["p2"])
            self.canvas.create_image(b3[0], b3[1], anchor="nw", image=self.glass_refs["p3"])
        else:
            for rect in (b1, b2, b3):
                self.canvas.create_rectangle(*rect, fill="#0D1712", outline="#00E676", width=2)

        self.m_txt = self.canvas.create_text(b1[0] + 16, b1[1] + 28, anchor="w", text=f"Morse: {fmt(self.morse)}", fill="#FFD600", font=("Arial", 20, "bold"))
        self.t_txt = self.canvas.create_text(b1[0] + 16, b1[1] + 74, anchor="w", text=f"Text:  {self.text}", fill="#00E676", font=("Menlo", 22, "bold"), width=(b1[2] - b1[0] - 32))

        self.pad_tint = self.canvas.create_rectangle(*b2, fill="", outline="#00E676", width=2)
        self.pad_txt = self.canvas.create_text((b2[0] + b2[2]) / 2, (b2[1] + b2[3]) / 2, text=t["idle"], fill="#E8F5E9", font=("Arial", 14, "bold"), justify="center")

        self.canvas.create_text((b3[0] + b3[2]) / 2, b3[1] + 20, text=t["guide"], fill="#00E676", font=("Arial", 12, "bold"))
        cols, rows = 3, 18
        cw = (b3[2] - b3[0] - 18) / cols
        rh = (b3[3] - b3[1] - 42) / rows
        for idx, (ch, cd) in enumerate(TEXT_TO_MORSE.items()):
            r, c = idx % rows, idx // rows
            color = "#FFD600" if ch.isdigit() else ("#00E5FF" if not ch.isalnum() else "#E8F5E9")
            self.canvas.create_text(b3[0] + 12 + c * cw, b3[1] + 42 + r * rh, anchor="w", text=f"{ch}: {fmt(cd)}", fill=color, font=("Arial", 10, "bold"))

        self.canvas.create_text(b2[0], h * 0.84, anchor="w", text=t["speed"], fill="#00E676", font=("Arial", 11, "bold"))
        self.l_btn.place(relx=0.98, rely=0.02, anchor="ne")
        self.scale.place(x=b2[0] + 115, y=int(h * 0.815), width=(b2[2] - b2[0] - 115))
        self.u_btn.place(x=b2[0], y=int(h * 0.90))
        self.c_btn.place(x=b2[0] + 150, y=int(h * 0.90))
        self.p_btn.place(x=b2[2], y=int(h * 0.90), anchor="ne")

    def on_pad_click(self, e):
        x1, y1, x2, y2 = self.pad_rect
        if x1 <= e.x <= x2 and y1 <= e.y <= y2: self.start_down()

    def toggle_lang(self):
        self.lang = "en" if self.lang == "ar" else "ar"
        t = LANG[self.lang]
        self.l_btn.config(text=t["btn"]); self.u_btn.config(text=t["undo"])
        self.c_btn.config(text=t["clear"]); self.p_btn.config(text=t["play"])
        self.redraw()

    def instant_send(self, e=None):
        if self.morse:
            self.text += MORSE_DICT.get(self.morse, "?"); self.morse = ""; self.r_start = time.perf_counter(); self.refresh()
        elif self.text and not self.text.endswith(" "):
            self.text += " "; self.r_start = 0; self.refresh()

    # منع تكرار نظام ماك الوهمي مع استجابة فورية 0ms
    def sp_press(self, e):
        if self.rel_timer:
            self.root.after_cancel(self.rel_timer)
            self.rel_timer = None
            return
        if not self.pressed:
            self.start_down()

    def sp_release(self, e):
        if self.rel_timer:
            self.root.after_cancel(self.rel_timer)
        self.rel_timer = self.root.after(12, self.commit_up)

    def start_down(self):
        self.r_start = 0
        self.pressed, self.p_start = True, time.perf_counter()
        self.canvas.itemconfig(self.pad_tint, outline="#00E676", width=4)
        self.canvas.itemconfig(self.pad_txt, text=LANG[self.lang]["dot"], fill="#00E676")

    def commit_up(self, e=None):
        self.rel_timer = None
        if not self.pressed: return
        self.pressed, now = False, time.perf_counter()
        dur = (now - self.p_start) - 0.012
        self.r_start = now
        sym = "." if dur < DASH_T else "-"
        play_instant(DOT_W if sym == "." else DASH_W)
        self.morse += sym
        self.canvas.itemconfig(self.pad_tint, outline="#00E676", width=2)
        self.canvas.itemconfig(self.pad_txt, text=LANG[self.lang]["idle"], fill="#E8F5E9")
        self.refresh()

    def loop(self):
        now = time.perf_counter()
        if self.pressed and (now - self.p_start) >= DASH_T:
            self.canvas.itemconfig(self.pad_tint, outline="#FF9100", width=4)
            self.canvas.itemconfig(self.pad_txt, text=LANG[self.lang]["dash"], fill="#FF9100")
        elif not self.pressed and self.r_start > 0:
            idle = now - self.r_start
            if self.morse and idle > self.letter_p:
                self.text += MORSE_DICT.get(self.morse, "?"); self.morse = ""; self.r_start = now; self.refresh()
            elif self.text and not self.text.endswith(" ") and idle > (self.letter_p * 2.4):
                self.text += " "; self.r_start = 0; self.refresh()
        self.root.after(2, self.loop)

    def refresh(self):
        self.canvas.itemconfig(self.m_txt, text=f"Morse: {fmt(self.morse)}")
        self.canvas.itemconfig(self.t_txt, text=f"Text:  {self.text}")

    def undo(self):
        if self.morse: self.morse = ""
        elif self.text: self.text = self.text[:-1]
        self.refresh()

    def clear(self):
        self.morse = ""; self.text = ""; self.refresh()

    def play_all(self):
        txt = self.text.strip()
        if not txt: return
        def run():
            for ch in txt.upper():
                if ch == " ": time.sleep(0.18)
                elif ch in TEXT_TO_MORSE:
                    for s in TEXT_TO_MORSE[ch]:
                        subprocess.run(["afplay", DOT_W if s == "." else DASH_W]); time.sleep(0.03)
                    time.sleep(0.08)
        threading.Thread(target=run, daemon=True).start()

root = tk.Tk()
MorseMacApp(root)
root.mainloop()
