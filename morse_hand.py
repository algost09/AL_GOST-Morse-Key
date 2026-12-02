import tkinter as tk
import time
import subprocess
import wave
import math
import struct
import threading

MORSE_DICT = {
    '.-': 'A', '-...': 'B', '-.-.': 'C', '-..': 'D', '.': 'E',
    '..-.': 'F', '--.': 'G', '....': 'H', '..': 'I', '.---': 'J',
    '-.-': 'K', '.-..': 'L', '--': 'M', '-.': 'N', '---': 'O',
    '.--.': 'P', '--.-': 'Q', '.-.': 'R', '...': 'S', '-': 'T',
    '..-': 'U', '...-': 'V', '.--': 'W', '-..-': 'X', '-.--': 'Y',
    '--..': 'Z',
    '-----': '0', '.----': '1', '..---': '2', '...--': '3',
    '....-': '4', '.....': '5', '-....': '6', '--...': '7',
    '---..': '8', '----.': '9'
}

TEXT_TO_MORSE = {v: k for k, v in MORSE_DICT.items()}

DASH_THRESHOLD = 0.14
LETTER_PAUSE = 0.32
WORD_PAUSE = 0.80
REPEAT_FILTER_MS = 65

def create_tone(filename, duration, freq=800, sample_rate=44100):
    num_samples = int(sample_rate * duration)
    fade_samples = int(sample_rate * 0.004)
    with wave.open(filename, 'w') as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        for i in range(num_samples):
            env = 1.0
            if i < fade_samples:
                env = i / fade_samples
            elif i > num_samples - fade_samples:
                env = (num_samples - i) / fade_samples
            val = int(32767.0 * 0.8 * env * math.sin(2.0 * math.pi * freq * i / sample_rate))
            wav_file.writeframesraw(struct.pack('<h', val))

DOT_WAV = "morse_fast_dot.wav"
DASH_WAV = "morse_fast_dash.wav"
create_tone(DOT_WAV, 0.045)
create_tone(DASH_WAV, 0.14)

def format_visual(code):
    return " ".join(code).replace(".", "•").replace("-", "▬")

class MorseSpaceApp:
    def __init__(self, root):
        self.root = root
        self.root.title("AL_GOST - ITU-R M.1677-1 Morse Key")
        
        win_w, win_h = 1060, 530
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        pos_x = (screen_w // 2) - (win_w // 2)
        pos_y = (screen_h // 2) - (win_h // 2)
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        
        self.root.configure(bg="#141414")

        self.is_pressed = False
        self.press_start = 0
        self.release_start = 0
        self.release_timer = None
        self.current_morse = ""
        self.decoded_text = ""

        self.setup_ui()
        self.update_loop()

    def setup_ui(self):
        header = tk.Label(
            self.root, text="AL_GOST | مفتاح شفرة مورس عبر زر المسافة (SPACE)",
            font=("Arial", 18, "bold"), bg="#141414", fg="#00E5FF"
        )
        header.pack(pady=(10, 2))

        sub_header = tk.Label(
            self.root, text="المعيار الدولي المعتمد: ITU-R M.1677-1 (International Telecommunication Union)",
            font=("Arial", 11), bg="#141414", fg="#90A4AE"
        )
        sub_header.pack(pady=(0, 6))

        main_frame = tk.Frame(self.root, bg="#141414")
        main_frame.pack(fill="both", expand=True, padx=18, pady=6)

        left_frame = tk.Frame(main_frame, bg="#141414")
        left_frame.pack(side="left", fill="both", expand=True, padx=(0, 14))

        display_box = tk.Frame(left_frame, bg="#1F1F1F", bd=2, relief="flat", padx=14, pady=12)
        display_box.pack(fill="x", pady=(0, 12))

        self.morse_label = tk.Label(
            display_box, text="Morse: ", font=("Arial", 20, "bold"),
            bg="#1F1F1F", fg="#FFD600", anchor="w"
        )
        self.morse_label.pack(fill="x")

        self.text_label = tk.Label(
            display_box, text="Text:  ", font=("Menlo", 22, "bold"),
            bg="#1F1F1F", fg="#00E676", anchor="w", wraplength=460, justify="left"
        )
        self.text_label.pack(fill="x", pady=(8, 0))

        self.pad = tk.Label(
            left_frame,
            text="اضغط على [ SPACE ] للكتابة التلقائية السريعة\n\nنقر سريع = نقطة ( • )  |  ضغطة مطولة قليلاً = شرطة ( ▬ )\nيتم إرسال الحرف تلقائياً بمجرد رفع إصبعك",
            font=("Arial", 14, "bold"),
            bg="#263238", fg="#ECEFF1",
            relief="ridge", bd=3
        )
        self.pad.pack(fill="both", expand=True)

        self.root.bind("<KeyPress-space>", self.on_space_press)
        self.root.bind("<KeyRelease-space>", self.on_space_release)
        self.pad.bind("<ButtonPress-1>", self.start_press)
        self.pad.bind("<ButtonRelease-1>", self.end_press)

        btn_frame = tk.Frame(left_frame, bg="#141414")
        btn_frame.pack(fill="x", pady=(10, 0))

        tk.Button(btn_frame, text="حذف آخر حرف (Backspace)", command=self.undo_last, bg="#37474F", fg="black", padx=10, pady=5, takefocus=0).pack(side="left", padx=(0, 6))
        tk.Button(btn_frame, text="مسح الكل (C)", command=self.clear_all, bg="#37474F", fg="black", padx=10, pady=5, takefocus=0).pack(side="left", padx=(0, 6))
        tk.Button(btn_frame, text="عزف النص بصوت مورس (S)", command=self.play_full_sequence, bg="#00838F", fg="black", padx=10, pady=5, takefocus=0).pack(side="right")

        self.root.bind("<BackSpace>", lambda e: self.undo_last())
        self.root.bind("c", lambda e: self.clear_all())
        self.root.bind("s", lambda e: self.play_full_sequence())

        # لوحة الدليل مع عرض واسع لعمود الأرقام حتى تظهر الشرطات الخمس كاملة
        guide_frame = tk.Frame(main_frame, bg="#1E1E1E", padx=14, pady=10)
        guide_frame.pack(side="right", fill="y")

        tk.Label(guide_frame, text="دليل ITU-R M.1677-1 الرسمي", font=("Arial", 12, "bold"), bg="#1E1E1E", fg="#00E5FF").pack(pady=(0, 8))

        all_items = list(TEXT_TO_MORSE.items())
        grid_frame = tk.Frame(guide_frame, bg="#1E1E1E")
        grid_frame.pack()

        for idx, (char, code) in enumerate(all_items):
            row = idx % 12
            col = idx // 12
            visual_code = format_visual(code)
            color = "#FFD600" if char.isdigit() else "#E0E0E0"
            col_width = 17 if col == 2 else 12
            lbl = tk.Label(
                grid_frame, text=f"{char}: {visual_code}", font=("Arial", 11, "bold"),
                bg="#1E1E1E", fg=color, anchor="w", width=col_width
            )
            lbl.grid(row=row, column=col, padx=5, pady=3)

    def on_space_press(self, event):
        if self.release_timer:
            self.root.after_cancel(self.release_timer)
            self.release_timer = None
        if not self.is_pressed:
            self.start_press()

    def on_space_release(self, event):
        if self.release_timer:
            self.root.after_cancel(self.release_timer)
        self.release_timer = self.root.after(REPEAT_FILTER_MS, self.end_press)

    def start_press(self, event=None):
        if self.is_pressed:
            return
        self.is_pressed = True
        self.press_start = time.time()
        self.pad.config(bg="#00C853", fg="#000000", text="نقطة ( • ) ...")

    def end_press(self, event=None):
        self.release_timer = None
        if not self.is_pressed:
            return
        self.is_pressed = False
        now = time.time()
        duration = (now - self.press_start) - (REPEAT_FILTER_MS / 1000.0)
        self.release_start = now

        if duration < DASH_THRESHOLD:
            symbol = "."
            subprocess.Popen(["afplay", DOT_WAV])
        else:
            symbol = "-"
            subprocess.Popen(["afplay", DASH_WAV])

        self.current_morse += symbol
        self.pad.config(
            bg="#263238", fg="#ECEFF1",
            text="اضغط على [ SPACE ] للكتابة التلقائية السريعة\n\nنقر سريع = نقطة ( • )  |  ضغطة مطولة قليلاً = شرطة ( ▬ )\nيتم إرسال الحرف تلقائياً بمجرد رفع إصبعك"
        )
        self.refresh_labels()

    def update_loop(self):
        if self.is_pressed:
            if (time.time() - self.press_start) >= DASH_THRESHOLD:
                self.pad.config(bg="#FF9100", fg="#000000", text="شرطة ( ▬ ) جاهزة!")
        elif self.release_start > 0:
            idle = time.time() - self.release_start
            if self.current_morse and idle > LETTER_PAUSE:
                letter = MORSE_DICT.get(self.current_morse, "?")
                self.decoded_text += letter
                self.current_morse = ""
                self.release_start = time.time()
                self.refresh_labels()
            elif self.decoded_text and not self.decoded_text.endswith(" ") and idle > WORD_PAUSE:
                self.decoded_text += " "
                self.release_start = 0
                self.refresh_labels()

        self.root.after(10, self.update_loop)

    def refresh_labels(self):
        visual = format_visual(self.current_morse)
        preview = f"  [{MORSE_DICT.get(self.current_morse, '?')}]" if self.current_morse else ""
        self.morse_label.config(text=f"Morse: {visual}{preview}")
        self.text_label.config(text=f"Text:  {self.decoded_text}")

    def undo_last(self):
        if self.current_morse:
            self.current_morse = ""
        elif self.decoded_text:
            self.decoded_text = self.decoded_text[:-1]
        self.refresh_labels()

    def clear_all(self):
        self.current_morse = ""
        self.decoded_text = ""
        self.refresh_labels()

    def play_full_sequence(self):
        text = self.decoded_text.strip()
        if not text:
            return
        def _runner():
            for char in text.upper():
                if char == " ":
                    time.sleep(0.22)
                elif char in TEXT_TO_MORSE:
                    for sym in TEXT_TO_MORSE[char]:
                        subprocess.run(["afplay", DOT_WAV if sym == "." else DASH_WAV])
                        time.sleep(0.03)
                    time.sleep(0.10)
        threading.Thread(target=_runner, daemon=True).start()

if __name__ == "__main__":
    root = tk.Tk()
    app = MorseSpaceApp(root)
    root.mainloop()
