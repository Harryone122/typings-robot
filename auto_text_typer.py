import ctypes
import threading
import time
import tkinter as tk
import winsound
from ctypes import wintypes
from tkinter import messagebox, ttk


INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_RETURN = 0x0D
VK_RIGHT = 0x27
VK_ESCAPE = 0x1B

INDENT_FULL = "完整打出縮排"
INDENT_AUTO_EDITOR = "目標視窗會自動縮排"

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


def _send_input(keyboard_input: KEYBDINPUT) -> None:
    input_data = INPUT(type=INPUT_KEYBOARD, ki=keyboard_input)
    sent = user32.SendInput(1, ctypes.byref(input_data), ctypes.sizeof(INPUT))
    if sent != 1:
        raise ctypes.WinError(ctypes.get_last_error())


def send_virtual_key(vk_code: int, is_key_up: bool) -> None:
    flags = KEYEVENTF_KEYUP if is_key_up else 0
    _send_input(
        KEYBDINPUT(
            wVk=vk_code,
            wScan=0,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        )
    )


def tap_virtual_key(vk_code: int) -> None:
    send_virtual_key(vk_code, is_key_up=False)
    send_virtual_key(vk_code, is_key_up=True)


def type_unicode_character(character: str) -> None:
    encoded = character.encode("utf-16-le", errors="surrogatepass")
    code_units = [
        int.from_bytes(encoded[index : index + 2], "little")
        for index in range(0, len(encoded), 2)
    ]
    for code_unit in code_units:
        _send_input(
            KEYBDINPUT(
                wVk=0,
                wScan=code_unit,
                dwFlags=KEYEVENTF_UNICODE,
                time=0,
                dwExtraInfo=0,
            )
        )
        _send_input(
            KEYBDINPUT(
                wVk=0,
                wScan=code_unit,
                dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                time=0,
                dwExtraInfo=0,
            )
        )


def escape_is_pressed() -> bool:
    return bool(user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)


def normalize_code_text(text: str, tab_spaces: int) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.replace("\t", " " * tab_spaces)


def remove_leading_spaces(line: str) -> str:
    return line.lstrip(" ")


class AutoTextTyperApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("程式碼自動打字")
        self.root.geometry("520x500")
        self.root.minsize(480, 420)

        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.paste_autostart_job: str | None = None

        self.interval_var = tk.StringVar(value="0.05")
        self.countdown_var = tk.StringVar(value="3")
        self.indent_size_var = tk.StringVar(value="4")
        self.indent_mode_var = tk.StringVar(value=INDENT_FULL)
        self.auto_start_on_paste_var = tk.BooleanVar(value=True)
        self.skip_auto_close_brace_var = tk.BooleanVar(value=True)
        self.topmost_var = tk.BooleanVar(value=False)
        self.notify_sound_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="請貼上程式碼")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        frame = ttk.Frame(self.root, padding=16)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        title = ttk.Label(frame, text="程式碼自動打字", font=("Microsoft JhengHei UI", 14, "bold"))
        title.grid(row=0, column=0, sticky="w", pady=(0, 10))

        text_frame = ttk.Frame(frame)
        text_frame.grid(row=1, column=0, sticky="nsew")
        text_frame.columnconfigure(0, weight=1)
        text_frame.rowconfigure(0, weight=1)

        self.text_input = tk.Text(text_frame, wrap="none", undo=True, height=12)
        self.text_input.grid(row=0, column=0, sticky="nsew")
        y_scrollbar = ttk.Scrollbar(text_frame, orient="vertical", command=self.text_input.yview)
        y_scrollbar.grid(row=0, column=1, sticky="ns")
        x_scrollbar = ttk.Scrollbar(text_frame, orient="horizontal", command=self.text_input.xview)
        x_scrollbar.grid(row=1, column=0, sticky="ew")
        self.text_input.configure(yscrollcommand=y_scrollbar.set, xscrollcommand=x_scrollbar.set)
        self.text_input.bind("<<Paste>>", self.on_paste)
        self.text_input.focus_set()

        settings = ttk.Frame(frame)
        settings.grid(row=2, column=0, sticky="ew", pady=(12, 4))
        settings.columnconfigure(1, weight=1)
        settings.columnconfigure(3, weight=1)

        ttk.Label(settings, text="每字間隔（秒）").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(settings, width=10, textvariable=self.interval_var).grid(row=0, column=1, sticky="ew", pady=4)

        ttk.Label(settings, text="開始前等待（秒）").grid(row=0, column=2, sticky="w", padx=(16, 8), pady=4)
        ttk.Entry(settings, width=10, textvariable=self.countdown_var).grid(row=0, column=3, sticky="ew", pady=4)

        ttk.Label(settings, text="縮排空白數").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(settings, width=10, textvariable=self.indent_size_var).grid(row=1, column=1, sticky="ew", pady=4)

        ttk.Label(settings, text="縮排方式").grid(row=1, column=2, sticky="w", padx=(16, 8), pady=4)
        ttk.Combobox(
            settings,
            textvariable=self.indent_mode_var,
            values=(INDENT_FULL, INDENT_AUTO_EDITOR),
            state="readonly",
            width=18,
        ).grid(row=1, column=3, sticky="ew", pady=4)

        options = ttk.Frame(frame)
        options.grid(row=3, column=0, sticky="ew", pady=(4, 8))
        options.columnconfigure((0, 1), weight=1)

        ttk.Checkbutton(
            options,
            text="貼上後自動開始",
            variable=self.auto_start_on_paste_var,
        ).grid(row=0, column=0, sticky="w", pady=2)
        ttk.Checkbutton(
            options,
            text="目標會自動補右大括號",
            variable=self.skip_auto_close_brace_var,
        ).grid(row=0, column=1, sticky="w", pady=2)
        ttk.Checkbutton(
            options,
            text="視窗置頂",
            variable=self.topmost_var,
            command=self.apply_topmost,
        ).grid(row=1, column=0, sticky="w", pady=2)
        ttk.Checkbutton(
            options,
            text="完成後播放通知音效",
            variable=self.notify_sound_var,
        ).grid(row=1, column=1, sticky="w", pady=2)

        button_row = ttk.Frame(frame)
        button_row.grid(row=4, column=0, sticky="ew", pady=(8, 8))
        button_row.columnconfigure((0, 1, 2), weight=1)

        self.start_button = ttk.Button(button_row, text="開始打字", command=self.start)
        self.start_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.stop_button = ttk.Button(button_row, text="停止", command=self.stop, state="disabled")
        self.stop_button.grid(row=0, column=1, sticky="ew", padx=6)

        ttk.Button(button_row, text="清空", command=self.clear_text).grid(row=0, column=2, sticky="ew", padx=(6, 0))

        ttk.Label(frame, textvariable=self.status_var, foreground="#0f766e").grid(
            row=5, column=0, sticky="w", pady=(4, 2)
        )
        ttk.Label(frame, text="倒數後請切到目標視窗。按 Esc 可停止。").grid(
            row=6, column=0, sticky="w", pady=(2, 0)
        )

    def on_paste(self, _event: tk.Event) -> None:
        if not self.auto_start_on_paste_var.get():
            return
        if self.paste_autostart_job is not None:
            self.root.after_cancel(self.paste_autostart_job)
        self.paste_autostart_job = self.root.after(250, self.start)

    def apply_topmost(self) -> None:
        self.root.attributes("-topmost", self.topmost_var.get())

    def clear_text(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        self.text_input.delete("1.0", "end")
        self.status_var.set("已清空")

    def start(self) -> None:
        self.paste_autostart_job = None
        if self.worker and self.worker.is_alive():
            return

        text = self.text_input.get("1.0", "end-1c")
        if not text:
            self.status_var.set("沒有可輸入的程式碼")
            return

        try:
            interval = float(self.interval_var.get())
            countdown = float(self.countdown_var.get())
            indent_size = int(self.indent_size_var.get())
        except ValueError:
            messagebox.showerror("設定錯誤", "請輸入數字。")
            return

        if interval < 0:
            messagebox.showerror("設定錯誤", "每字間隔不能小於 0 秒。")
            return
        if countdown < 0:
            messagebox.showerror("設定錯誤", "開始前等待不能小於 0 秒。")
            return
        if indent_size < 1 or indent_size > 16:
            messagebox.showerror("設定錯誤", "縮排空白數請設定在 1 到 16 之間。")
            return

        self.stop_event.clear()
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status_var.set("準備開始")

        normalized_text = normalize_code_text(text, indent_size)
        self.worker = threading.Thread(
            target=self._run,
            args=(
                normalized_text,
                interval,
                countdown,
                self.indent_mode_var.get(),
                self.skip_auto_close_brace_var.get(),
            ),
            daemon=True,
        )
        self.worker.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.status_var.set("正在停止")

    def on_close(self) -> None:
        self.stop_event.set()
        self.root.destroy()

    def _run(
        self,
        text: str,
        interval: float,
        countdown: float,
        indent_mode: str,
        skip_auto_close_brace: bool,
    ) -> None:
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

            self._type_code(text, interval, indent_mode, skip_auto_close_brace)
            if self._should_stop():
                self._finish("已停止")
                return
            self._finish("完成", play_sound=True)
        except Exception as exc:
            self._finish(f"發生錯誤：{exc}")

    def _type_code(
        self,
        text: str,
        interval: float,
        indent_mode: str,
        skip_auto_close_brace: bool,
    ) -> None:
        lines = text.split("\n")
        total_lines = len(lines)

        for line_index, line in enumerate(lines, start=1):
            if self._should_stop():
                return
            if line_index > 1:
                tap_virtual_key(VK_RETURN)
                if interval > 0 and self._wait_or_stop(interval):
                    return

            text_to_type = remove_leading_spaces(line) if indent_mode == INDENT_AUTO_EDITOR else line
            for character in text_to_type:
                if self._should_stop():
                    return
                if skip_auto_close_brace and character == "}":
                    tap_virtual_key(VK_RIGHT)
                else:
                    type_unicode_character(character)
                if interval > 0 and self._wait_or_stop(interval):
                    return

            self._set_status(f"輸入中：第 {line_index}/{total_lines} 行")
            if interval > 0 and self._wait_or_stop(interval):
                return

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
        if play_sound and self.notify_sound_var.get():
            self.play_notification_sound()

    def play_notification_sound(self) -> None:
        try:
            winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except RuntimeError:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)


def main() -> None:
    root = tk.Tk()
    AutoTextTyperApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
