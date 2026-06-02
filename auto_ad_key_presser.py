import ctypes
import threading
import time
import tkinter as tk
import winsound
from ctypes import wintypes
from tkinter import messagebox, ttk


INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002

VK_A = 0x41
VK_D = 0x44
VK_ESCAPE = 0x1B

ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class INPUTUNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", INPUTUNION),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short


def _send_keyboard_input(vk_code: int, is_key_up: bool) -> None:
    flags = KEYEVENTF_KEYUP if is_key_up else 0
    keyboard_input = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(
            wVk=vk_code,
            wScan=0,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        ),
    )
    sent = user32.SendInput(1, ctypes.byref(keyboard_input), ctypes.sizeof(INPUT))
    if sent != 1:
        raise ctypes.WinError(ctypes.get_last_error())


def key_down(vk_code: int) -> None:
    _send_keyboard_input(vk_code, is_key_up=False)


def key_up(vk_code: int) -> None:
    _send_keyboard_input(vk_code, is_key_up=True)


def escape_is_pressed() -> bool:
    return bool(user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)


class AutoADApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("AD 自動輸入")
        self.root.resizable(False, False)

        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None

        self.duration_var = tk.StringVar(value="10")
        self.interval_var = tk.StringVar(value="0.20")
        self.hold_var = tk.StringVar(value="50")
        self.countdown_var = tk.StringVar(value="3")
        self.minimize_var = tk.BooleanVar(value=True)
        self.topmost_var = tk.BooleanVar(value=False)
        self.notify_sound_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="準備就緒")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self) -> None:
        padding = {"padx": 12, "pady": 6}

        frame = ttk.Frame(self.root, padding=16)
        frame.grid(row=0, column=0, sticky="nsew")

        title = ttk.Label(frame, text="AD 自動輸入", font=("Microsoft JhengHei UI", 14, "bold"))
        title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        ttk.Label(frame, text="持續時間（秒）").grid(row=1, column=0, sticky="w", **padding)
        ttk.Entry(frame, width=16, textvariable=self.duration_var).grid(row=1, column=1, sticky="ew", **padding)

        ttk.Label(frame, text="A / D 間隔（秒）").grid(row=2, column=0, sticky="w", **padding)
        ttk.Entry(frame, width=16, textvariable=self.interval_var).grid(row=2, column=1, sticky="ew", **padding)

        ttk.Label(frame, text="按住時間（毫秒）").grid(row=3, column=0, sticky="w", **padding)
        ttk.Entry(frame, width=16, textvariable=self.hold_var).grid(row=3, column=1, sticky="ew", **padding)

        ttk.Label(frame, text="開始前等待（秒）").grid(row=4, column=0, sticky="w", **padding)
        ttk.Entry(frame, width=16, textvariable=self.countdown_var).grid(row=4, column=1, sticky="ew", **padding)

        ttk.Checkbutton(frame, text="開始後最小化視窗", variable=self.minimize_var).grid(
            row=5, column=0, columnspan=2, sticky="w", padx=12, pady=(6, 10)
        )
        ttk.Checkbutton(
            frame,
            text="視窗置頂",
            variable=self.topmost_var,
            command=self.apply_topmost,
        ).grid(row=6, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 10))
        ttk.Checkbutton(
            frame,
            text="完成後播放通知音效",
            variable=self.notify_sound_var,
        ).grid(row=7, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 10))

        button_row = ttk.Frame(frame)
        button_row.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(4, 10))
        button_row.columnconfigure((0, 1), weight=1)

        self.start_button = ttk.Button(button_row, text="開始", command=self.start)
        self.start_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.stop_button = ttk.Button(button_row, text="停止", command=self.stop, state="disabled")
        self.stop_button.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        ttk.Label(frame, textvariable=self.status_var, foreground="#0f766e").grid(
            row=9, column=0, columnspan=2, sticky="w", padx=12, pady=(4, 2)
        )
        ttk.Label(frame, text="按 Esc 可停止。開始後請切到要輸入的視窗。").grid(
            row=10, column=0, columnspan=2, sticky="w", padx=12, pady=(2, 0)
        )

    def apply_topmost(self) -> None:
        self.root.attributes("-topmost", self.topmost_var.get())

    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return

        try:
            duration = float(self.duration_var.get())
            interval = float(self.interval_var.get())
            hold_ms = float(self.hold_var.get())
            countdown = float(self.countdown_var.get())
        except ValueError:
            messagebox.showerror("設定錯誤", "請輸入數字。")
            return

        if duration <= 0:
            messagebox.showerror("設定錯誤", "持續時間必須大於 0 秒。")
            return
        if interval < 0.01:
            messagebox.showerror("設定錯誤", "A / D 間隔至少要 0.01 秒。")
            return
        if hold_ms < 1 or hold_ms > 5000:
            messagebox.showerror("設定錯誤", "按住時間請設定在 1 到 5000 毫秒之間。")
            return
        if countdown < 0:
            messagebox.showerror("設定錯誤", "開始前等待不能小於 0 秒。")
            return

        self.stop_event.clear()
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status_var.set("準備開始")

        self.worker = threading.Thread(
            target=self._run,
            args=(duration, interval, hold_ms / 1000, countdown),
            daemon=True,
        )
        self.worker.start()

        if self.minimize_var.get():
            self.root.after(150, self.root.iconify)

    def stop(self) -> None:
        self.stop_event.set()
        self.status_var.set("正在停止")

    def on_close(self) -> None:
        self.stop_event.set()
        self.root.destroy()

    def _run(self, duration: float, interval: float, hold_seconds: float, countdown: float) -> None:
        try:
            if countdown > 0:
                countdown_end = time.monotonic() + countdown
                while True:
                    remaining = countdown_end - time.monotonic()
                    if remaining <= 0:
                        break
                    if self._should_stop():
                        self._finish("已停止")
                        return
                    self._set_status(f"{remaining:.1f} 秒後開始")
                    if self.stop_event.wait(0.05):
                        self._finish("已停止")
                        return

            end_time = time.monotonic() + duration
            key_sequence = ((VK_A, "A"), (VK_D, "D"))
            key_index = 0

            while time.monotonic() < end_time:
                if self._should_stop():
                    self._finish("已停止")
                    return

                vk_code, label = key_sequence[key_index]
                self._set_status(f"執行中：送出 {label}")
                self._tap_key(vk_code, hold_seconds)

                key_index = 1 - key_index
                if self._wait_or_stop(interval):
                    self._finish("已停止")
                    return

            self._finish("完成", play_sound=True)
        except Exception as exc:
            self._finish(f"發生錯誤：{exc}")

    def _tap_key(self, vk_code: int, hold_seconds: float) -> None:
        key_down(vk_code)
        try:
            self._wait_or_stop(hold_seconds)
        finally:
            key_up(vk_code)

    def _wait_or_stop(self, seconds: float) -> bool:
        end_time = time.monotonic() + seconds
        while time.monotonic() < end_time:
            if self._should_stop():
                return True
            wait_time = min(0.02, end_time - time.monotonic())
            if wait_time > 0 and self.stop_event.wait(wait_time):
                return True
        return self._should_stop()

    def _should_stop(self) -> bool:
        return self.stop_event.is_set() or escape_is_pressed()

    def _set_status(self, text: str) -> None:
        self.root.after(0, self.status_var.set, text)

    def _finish(self, text: str, play_sound: bool = False) -> None:
        self.root.after(0, self._finish_on_ui, text, play_sound)

    def _finish_on_ui(self, text: str, play_sound: bool = False) -> None:
        self.status_var.set(text)
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        if self.root.state() == "iconic":
            self.root.deiconify()
        if play_sound and self.notify_sound_var.get():
            self.play_notification_sound()

    def play_notification_sound(self) -> None:
        try:
            winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except RuntimeError:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)


def main() -> None:
    root = tk.Tk()
    AutoADApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
