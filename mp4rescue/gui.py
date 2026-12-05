"""Interfaz gráfica (customtkinter)."""
import os
import queue
import subprocess
import sys
import threading

from .core import Motor
from .i18n import detect_lang, tr


def main():
    lang = detect_lang()
    try:
        import customtkinter as ctk
    except ImportError:
        sys.exit(tr(lang, "g_missing"))
    from tkinter import filedialog, messagebox

    T = lambda k, **kw: tr(lang, k, **kw)  # noqa: E731
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    ACCENT, ACCENT_H, GREY, GREY_H = "#2FA38A", "#27876F", "#3a4450", "#4a5562"

    class App(ctk.CTk):
        def __init__(self):
            super().__init__()
            self.title(T("g_title"))
            self.geometry("780x660")
            self.minsize(700, 600)
            self.q = queue.Queue()
            self.archivo = self.salida = None
            self.busy = False
            self.grid_columnconfigure(0, weight=1)
            self.grid_rowconfigure(4, weight=1)

            head = ctk.CTkFrame(self, fg_color="transparent")
            head.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 6))
            ctk.CTkLabel(head, text=T("g_title"), font=ctk.CTkFont(size=26, weight="bold")).pack(anchor="w")
            ctk.CTkLabel(head, text=T("g_sub"), text_color="#9aa4ad", font=ctk.CTkFont(size=13)).pack(anchor="w", pady=(2, 0))

            card = ctk.CTkFrame(self, corner_radius=14)
            card.grid(row=1, column=0, sticky="ew", padx=28, pady=12)
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(card, text=T("g_step1"), font=ctk.CTkFont(size=14, weight="bold")).grid(
                row=0, column=0, sticky="w", padx=18, pady=(14, 4))
            self.lbl = ctk.CTkLabel(card, text=T("g_none"), anchor="w", text_color="#9aa4ad")
            self.lbl.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 14))
            ctk.CTkButton(card, text=T("g_select"), width=130, command=self.pick, fg_color=GREY,
                          hover_color=GREY_H).grid(row=0, column=1, rowspan=2, padx=18)

            self.btn = ctk.CTkButton(self, text=T("g_repair"), height=48, corner_radius=12, state="disabled",
                                     font=ctk.CTkFont(size=16, weight="bold"), fg_color=ACCENT,
                                     hover_color=ACCENT_H, command=self.start)
            self.btn.grid(row=2, column=0, sticky="ew", padx=28, pady=(4, 8))

            adv = ctk.CTkFrame(self, fg_color="transparent")
            adv.grid(row=3, column=0, sticky="ew", padx=28)
            ctk.CTkLabel(adv, text=T("g_fps"), text_color="#9aa4ad").pack(side="left")
            self.fps = ctk.CTkEntry(adv, width=60)
            self.fps.insert(0, "25")
            self.fps.pack(side="left", padx=8)

            box = ctk.CTkFrame(self, corner_radius=14)
            box.grid(row=4, column=0, sticky="nsew", padx=28, pady=12)
            box.grid_columnconfigure(0, weight=1)
            box.grid_rowconfigure(2, weight=1)
            self.state = ctk.CTkLabel(box, text=T("g_ready"), anchor="w", font=ctk.CTkFont(size=13, weight="bold"))
            self.state.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 6))
            self.bar = ctk.CTkProgressBar(box, progress_color=ACCENT)
            self.bar.set(0)
            self.bar.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 10))
            self.txt = ctk.CTkTextbox(box, font=ctk.CTkFont(family="Consolas", size=12), wrap="word")
            self.txt.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 14))
            self.txt.configure(state="disabled")

            foot = ctk.CTkFrame(self, fg_color="transparent")
            foot.grid(row=5, column=0, sticky="ew", padx=28, pady=(0, 18))
            ctk.CTkLabel(foot, text=T("g_foot"), text_color="#7d8791", font=ctk.CTkFont(size=11)).pack(side="left")
            self.btn_open = ctk.CTkButton(foot, text=T("g_open"), width=120, command=self.open_folder,
                                          fg_color=GREY, hover_color=GREY_H)
            self.after(100, self.poll)

        def log(self, text):
            self.txt.configure(state="normal")
            self.txt.insert("end", text + "\n")
            self.txt.see("end")
            self.txt.configure(state="disabled")

        def pick(self):
            p = filedialog.askopenfilename(title=T("g_pick_title"))
            if p:
                self.archivo = p
                self.lbl.configure(text=f"{os.path.basename(p)}   ({os.path.getsize(p) / 1e6:,.0f} MB)", text_color="white")
                self.btn.configure(state="normal")

        def start(self, ref=None):
            if self.busy or not self.archivo:
                return
            if not self.salida or ref is None:
                base = os.path.splitext(os.path.basename(self.archivo))[0] + "_repaired.mp4"
                s = filedialog.asksaveasfilename(title=T("g_save_title"), defaultextension=".mp4",
                                                 initialfile=base, filetypes=[("MP4", "*.mp4")])
                if not s:
                    return
                self.salida = s
            if os.path.abspath(self.salida) == os.path.abspath(self.archivo):
                messagebox.showerror(T("g_error"), T("g_same"))
                return
            try:
                fps = float(self.fps.get().replace(",", "."))
            except ValueError:
                fps = 25.0
            self.busy = True
            self.btn.configure(state="disabled", text=T("g_working"))
            self.btn_open.pack_forget()
            self.bar.set(0)
            self.state.configure(text_color="white")
            threading.Thread(target=self.work, args=(fps, ref), daemon=True).start()

        def work(self, fps, ref):
            motor = Motor(lambda t: self.q.put(("log", t)), lambda f, t: self.q.put(("prog", f, t)), lang)
            est, msg = motor.reparar(self.archivo, self.salida, fps, ref)
            self.q.put(("end", est, msg))

        def poll(self):
            try:
                while True:
                    ev = self.q.get_nowait()
                    if ev[0] == "log":
                        self.log(ev[1])
                    elif ev[0] == "prog":
                        self.bar.set(min(max(ev[1], 0), 1))
                        self.state.configure(text=ev[2])
                    else:
                        self.finish(ev[1], ev[2])
            except queue.Empty:
                pass
            self.after(100, self.poll)

        def finish(self, est, msg):
            self.busy = False
            self.btn.configure(state="normal", text=T("g_repair"))
            self.log("\n" + msg)
            if est == "ok":
                self.bar.set(1)
                self.state.configure(text=T("g_ok"), text_color=ACCENT)
                self.btn_open.pack(side="right")
                messagebox.showinfo(T("g_done"), msg)
            elif est == "necesita_ref":
                self.state.configure(text=T("g_state_ref"), text_color="#e0b341")
                if messagebox.askokcancel(T("g_ref_title"), msg):
                    r = filedialog.askopenfilename(title=T("g_ref_pick"))
                    if r:
                        self.start(ref=r)
            elif est == "sano":
                self.state.configure(text=T("g_state_intact"), text_color="#e0b341")
                messagebox.showinfo(T("g_notice"), msg)
            else:
                self.state.configure(text=T("g_state_err"), text_color="#e5534b")
                messagebox.showerror(T("g_error"), msg)

        def open_folder(self):
            d = os.path.dirname(os.path.abspath(self.salida))
            if sys.platform.startswith("win"):
                os.startfile(d)  # noqa
            elif sys.platform == "darwin":
                subprocess.run(["open", d])
            else:
                subprocess.run(["xdg-open", d])

    App().mainloop()


if __name__ == "__main__":
    main()
