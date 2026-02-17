"""
"키보드" 음성 명령 시 팝업되는 텍스트 입력 창
- tkinter 기반, asyncio와 별도 스레드에서 실행
- Enter 누르면 입력값을 asyncio.Future에 전달
- 비밀번호 모드(show="*") 지원
"""
import asyncio
import threading
import tkinter as tk
from tkinter import ttk


class KeyboardInputUI:
    def __init__(self):
        self._result_future = None
        self._loop = None

    async def get_input(
        self,
        prompt="입력하세요",
        is_password=False,
        title="키보드 입력",
    ):
        """
        팝업을 띄우고 사용자 입력을 기다림 (async).
        반환: 입력된 문자열, 취소 시 None
        """
        self._loop = asyncio.get_running_loop()
        self._result_future = self._loop.create_future()

        t = threading.Thread(
            target=self._show_window,
            args=(prompt, is_password, title),
            daemon=True,
        )
        t.start()

        result = await self._result_future
        return result

    def _show_window(self, prompt, is_password, title):
        root = tk.Tk()
        root.title(title)
        root.geometry("450x200")
        root.attributes("-topmost", True)
        root.configure(bg="#2b2b2b")

        root.update_idletasks()
        x = (root.winfo_screenwidth() // 2) - 225
        y = (root.winfo_screenheight() // 2) - 100
        root.geometry(f"+{x}+{y}")

        ttk.Style().theme_use("clam")

        label = tk.Label(
            root,
            text=prompt,
            font=("맑은 고딕", 12),
            fg="white",
            bg="#2b2b2b",
        )
        label.pack(pady=(20, 10))

        entry = tk.Entry(
            root,
            font=("맑은 고딕", 14),
            width=35,
            show="*" if is_password else "",
        )
        entry.pack(pady=5)
        entry.focus_set()

        submitted = {"value": None}

        def on_submit(event=None):
            submitted["value"] = entry.get()
            root.destroy()

        def on_cancel():
            submitted["value"] = None
            root.destroy()

        entry.bind("<Return>", on_submit)
        entry.bind("<Escape>", lambda e: on_cancel())

        btn_frame = tk.Frame(root, bg="#2b2b2b")
        btn_frame.pack(pady=15)

        tk.Button(
            btn_frame,
            text="확인 (Enter)",
            command=on_submit,
            font=("맑은 고딕", 10),
            width=12,
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            btn_frame,
            text="취소 (Esc)",
            command=on_cancel,
            font=("맑은 고딕", 10),
            width=12,
        ).pack(side=tk.LEFT, padx=5)

        root.protocol("WM_DELETE_WINDOW", on_cancel)
        root.mainloop()

        if self._loop and self._result_future:
            self._loop.call_soon_threadsafe(
                self._result_future.set_result, submitted["value"]
            )


keyboard_ui = KeyboardInputUI()


if __name__ == "__main__":
    async def test():
        result = await keyboard_ui.get_input(
            "네이버 비밀번호를 입력하세요", is_password=True
        )
        print(f"입력값: {result}")

    asyncio.run(test())
