import tkinter as tk
import time, subprocess, wave, math, struct, threading

MORSE_DICT = {
    '.-': 'A', '-...': 'B', '-.-.': 'C', '-..': 'D', '.': 'E',
    '..-.': 'F', '--.': 'G', '....': 'H', '..': 'I', '.---': 'J',
    '-.-': 'K', '.-..': 'L', '--': 'M', '-.': 'N', '---': 'O',
    '.--.': 'P', '--.-': 'Q', '.-.': 'R', '...': 'S', '-': 'T',
    '..-': 'U', '...-': 'V', '.--': 'W', '-..-': 'X', '-.--': 'Y',
    '--..': 'Z', '-----': '0', '.----': '1', '..---': '2', '...--': '3',
    '....-': '4', '.....': '5', '-....': '6', '--...': '7', '---..': '8',
    '----.': '9'
}
TEXT_TO_MORSE = {v: k for k, v in MORSE_DICT.items()}
DASH_T, LETTER_P, WORD_P, FILTER_MS = 0.14, 0.32, 0.80, 65

LANG = {
    "ar": {
        "title": "AL_GOST | مفتاح شفرة مورس عبر زر المسافة (macOS)",
        "sub": "المعيار الدولي المعتمد: ITU-R M.1677-1 (الاتحاد الدولي للاتصالات)",
        "btn": "English",
        "idle": "اضغط على [ SPACE ] للكتابة التلقائية السريعة\n\nنقر سريع = نقطة ( • )  |  ضغطة مطولة قليلاً = شرطة ( ▬ )\nيتم إرسال الحرف تلقائياً بمجرد رفع إصبعك",
        "dot": "نقطة ( • ) ...", "dash": "شرطة ( ▬ ) جاهزة!",
        "undo": "حذف آخر حرف (Backspace)", "clear": "مسح الكل (C)",
        "play": "عزف النص بصوت مورس (S)", "guide": "دليل ITU-R M.1677-1 الرسمي"
    },
    "en": {
        "title": "AL_GOST | Spacebar Morse Code Key (macOS)",
        "sub": "International Standard: ITU-R M.1677-1 (International Telecommunication Union)",
        "btn": "عربي",
        "idle": "Press [ SPACE ] for fast automatic typing\n\nShort Tap = Dot ( • )  |  Short Hold = Dash ( ▬ )\nCharacter is sent automatically upon release",
        "dot": "Dot ( • ) ...", "dash": "Dash ( ▬ ) Ready!",
        "undo": "Undo Last (Backspace)", "clear": "Clear All (C)",
        "play": "Play Morse Audio (S)", "guide": "ITU-R M.1677-1 Official Guide"
    }
}

def make_wav(fn, dur, freq=800, sr=44100):
    n, f = int(sr * dur), int(sr * 0.004)
    with wave.open(fn, 'w') as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        for i in range(n):
            env = i / f if i < f else ((n - i) / f if i > n - f else 1.0)
            wf.writeframesraw(struct.pack('<h', int(26000 * env * math.sin(6.28318 * freq * i / sr))))

DOT_W, DASH_W = "morse_dot.wav", "morse_dash.wav"
make_wav(DOT_W, 0.045); make_wav(DASH_W, 0.14)
fmt = lambda c: " ".join(c).replace(".", "•").replace("-", "▬")

class MorseMacApp:
    def __init__(self, root):
        self.root = root
        self.root.title("AL_GOST - macOS Morse Key (ITU-R M.1677-1)")
        w, h = 1060, 540
        x = (root.winfo_screenwidth() - w) // 2
        y = (root.winfo_screenheight() - h) // 2
        root.geometry(f"{w}x{h}+{x}+{y}")
        root.configure(bg="#141414")

        self.lang, self.pressed, self.p_start, self.r_start, self.r_timer = "ar", False, 0, 0, None
        self.morse, self.text = "", ""
        self.build_ui()
        self.loop()

    def build_ui(self):
        t = LANG[self.lang]
        top = tk.Frame(self.root, bg="#141414")
        top.pack(fill="x", padx=18, pady=(10, 2))
        self.l_btn = tk.Button(top, text=t["btn"], command=self.toggle_lang, font=("Arial", 12, "bold"), bg="#00838F", fg="black", padx=12, pady=3, takefocus=0)
        self.l_btn.pack(side="right")
        self.h_lbl = tk.Label(top, text=t["title"], font=("Arial", 18, "bold"), bg="#141414", fg="#00E5FF")
        self.h_lbl.pack()
        self.s_lbl = tk.Label(self.root, text=t["sub"], font=("Arial", 11), bg="#141414", fg="#90A4AE")
        self.s_lbl.pack(pady=(0, 6))

        main = tk.Frame(self.root, bg="#141414")
        main.pack(fill="both", expand=True, padx=18, pady=6)
        left = tk.Frame(main, bg="#141414")
        left.pack(side="left", fill="both", expand=True, padx=(0, 14))

        box = tk.Frame(left, bg="#1F1F1F", padx=14, pady=12)
        box.pack(fill="x", pady=(0, 12))
        self.m_lbl = tk.Label(box, text="Morse: ", font=("Arial", 20, "bold"), bg="#1F1F1F", fg="#FFD600", anchor="w")
        self.m_lbl.pack(fill="x")
        self.t_lbl = tk.Label(box, text="Text:  ", font=("Menlo", 22, "bold"), bg="#1F1F1F", fg="#00E676", anchor="w", wraplength=460, justify="left")
        self.t_lbl.pack(fill="x", pady=(8, 0))

        self.pad = tk.Label(left, text=t["idle"], font=("Arial", 14, "bold"), bg="#263238", fg="#ECEFF1", relief="ridge", bd=3)
        self.pad.pack(fill="both", expand=True)

        self.root.bind("<KeyPress-space>", self.sp_down)
        self.root.bind("<KeyRelease-space>", self.sp_up)
        self.pad.bind("<ButtonPress-1>", self.down)
        self.pad.bind("<ButtonRelease-1>", self.up)

        btns = tk.Frame(left, bg="#141414")
        btns.pack(fill="x", pady=(10, 0))
        self.u_btn = tk.Button(btns, text=t["undo"], command=self.undo, bg="#37474F", fg="black", padx=10, pady=5, takefocus=0)
        self.u_btn.pack(side="left", padx=(0, 6))
        self.c_btn = tk.Button(btns, text=t["clear"], command=self.clear, bg="#37474F", fg="black", padx=10, pady=5, takefocus=0)
        self.c_btn.pack(side="left", padx=(0, 6))
        self.p_btn = tk.Button(btns, text=t["play"], command=self.play_all, bg="#00838F", fg="black", padx=10, pady=5, takefocus=0)
        self.p_btn.pack(side="right")

        self.root.bind("<BackSpace>", lambda e: self.undo())
        self.root.bind("c", lambda e: self.clear())
        self.root.bind("s", lambda e: self.play_all())

        guide = tk.Frame(main, bg="#1E1E1E", padx=14, pady=10)
        guide.pack(side="right", fill="y")
        self.g_lbl = tk.Label(guide, text=t["guide"], font=("Arial", 12, "bold"), bg="#1E1E1E", fg="#00E5FF")
        self.g_lbl.pack(pady=(0, 8))
        grid = tk.Frame(guide, bg="#1E1E1E")
        grid.pack()
        for idx, (ch, cd) in enumerate(TEXT_TO_MORSE.items()):
            r, c = idx % 12, idx // 12
            tk.Label(grid, text=f"{ch}: {fmt(cd)}", font=("Arial", 11, "bold"), bg="#1E1E1E", fg=("#FFD600" if ch.isdigit() else "#E0E0E0"), anchor="w", width=(17 if c == 2 else 12)).grid(row=r, column=c, padx=5, pady=3)

    def toggle_lang(self):
        self.lang = "en" if self.lang == "ar" else "ar"
        t = LANG[self.lang]
        self.l_btn.config(text=t["btn"]); self.h_lbl.config(text=t["title"]); self.s_lbl.config(text=t["sub"])
        self.pad.config(text=t["idle"]); self.u_btn.config(text=t["undo"]); self.c_btn.config(text=t["clear"])
        self.p_btn.config(text=t["play"]); self.g_lbl.config(text=t["guide"])

    def sp_down(self, e):
        if self.r_timer: self.root.after_cancel(self.r_timer); self.r_timer = None
        if not self.pressed: self.down()

    def sp_up(self, e):
        if self.r_timer: self.root.after_cancel(self.r_timer)
        self.r_timer = self.root.after(FILTER_MS, self.up)

    def down(self, e=None):
        if self.pressed: return
        self.pressed, self.p_start = True, time.time()
        self.pad.config(bg="#00C853", fg="#000000", text=LANG[self.lang]["dot"])

    def up(self, e=None):
        self.r_timer = None
        if not self.pressed: return
        self.pressed, now = False, time.time()
        dur = (now - self.p_start) - (FILTER_MS / 1000.0)
        self.r_start = now
        sym = "." if dur < DASH_T else "-"
        subprocess.Popen(["afplay", DOT_W if sym == "." else DASH_W])
        self.morse += sym
        self.pad.config(bg="#263238", fg="#ECEFF1", text=LANG[self.lang]["idle"])
        self.refresh()

    def loop(self):
        if self.pressed and (time.time() - self.p_start) >= DASH_T:
            self.pad.config(bg="#FF9100", fg="#000000", text=LANG[self.lang]["dash"])
        elif not self.pressed and self.r_start > 0:
            idle = time.time() - self.r_start
            if self.morse and idle > LETTER_P:
                self.text += MORSE_DICT.get(self.morse, "?"); self.morse = ""; self.r_start = time.time(); self.refresh()
            elif self.text and not self.text.endswith(" ") and idle > WORD_P:
                self.text += " "; self.r_start = 0; self.refresh()
        self.root.after(10, self.loop)

    def refresh(self):
        prev = f"  [{MORSE_DICT.get(self.morse, '?')}]" if self.morse else ""
        self.m_lbl.config(text=f"Morse: {fmt(self.morse)}{prev}")
        self.t_lbl.config(text=f"Text:  {self.text}")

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
                if ch == " ": time.sleep(0.22)
                elif ch in TEXT_TO_MORSE:
                    for s in TEXT_TO_MORSE[ch]:
                        subprocess.run(["afplay", DOT_W if s == "." else DASH_W]); time.sleep(0.03)
                    time.sleep(0.10)
        threading.Thread(target=run, daemon=True).start()

root = tk.Tk()
MorseMacApp(root)
root.mainloop()
