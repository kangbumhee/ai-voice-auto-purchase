# settings_ui.py — 전면 개선판 v3
# 글씨체 개선, 구글시트 상세 가이드+링크, URL 입력, 재구매, 복수 카드, 사이트별 카드매핑, 학습 흐름 조회

import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox, ttk
import json
import os
import subprocess
import threading
import webbrowser
from datetime import datetime
from pathlib import Path

# ──────────────────────────────────────────────
# 경로 (프로젝트 루트 기준)
# ──────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
USER_MEMORY_PATH = str(BASE_DIR / "user_memory.json")
APP_CONFIG_PATH = str(BASE_DIR / "app_config.json")
SITE_MEMORY_PATH = str(BASE_DIR / "site_memory.json")
DB_PATH = str(BASE_DIR / "purchase_history.db")

# ──────────────────────────────────────────────
# 폰트 & 테마 상수
# ──────────────────────────────────────────────
FONT_FAMILY = "Malgun Gothic"  # 시스템 등록명 (맑은 고딕)
FONT_SIZE = 14
FONT_SMALL = 12
FONT_LARGE = 16
FONT_TITLE = 20
FONT_LOG = ("Consolas", 13)

FONT_DEFAULT = (FONT_FAMILY, FONT_SIZE)
FONT_BOLD = (FONT_FAMILY, FONT_SIZE, "bold")
FONT_SMALL_NORMAL = (FONT_FAMILY, FONT_SMALL)
FONT_LARGE_NORMAL = (FONT_FAMILY, FONT_LARGE)
FONT_TITLE_BOLD = (FONT_FAMILY, FONT_TITLE, "bold")

# 색상 팔레트 (다크 테마)
COLORS = {
    "bg_dark": "#1a1a2e",
    "bg_card": "#16213e",
    "bg_input": "#0f3460",
    "accent": "#e94560",
    "accent_hover": "#ff6b6b",
    "accent_green": "#00b894",
    "accent_blue": "#0984e3",
    "accent_yellow": "#fdcb6e",
    "text_primary": "#ffffff",
    "text_secondary": "#b2bec3",
    "text_muted": "#636e72",
    "border": "#2d3436",
    "success": "#00b894",
    "warning": "#fdcb6e",
    "danger": "#d63031",
    "link": "#74b9ff",
}


# ──────────────────────────────────────────────
# 유틸리티
# ──────────────────────────────────────────────
def load_json(path, default=None):
    if default is None:
        default = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_purchase_history_from_db():
    """구매 이력 조회 (purchase_db.get_purchase_history)"""
    try:
        from purchase_backend.purchase_db import get_purchase_history
        rows = get_purchase_history(limit=100)
        return rows
    except Exception:
        return []


# ──────────────────────────────────────────────
# 메인 앱
# ──────────────────────────────────────────────
class SettingsApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("AI 매입 비서 — 설정 관리")
        self.geometry("1100x780")
        self.minsize(900, 650)

        # 데이터 로드
        self.user_memory = load_json(USER_MEMORY_PATH, {
            "sites": [],
            "accounts": {},
            "cards": [],
            "site_card_mapping": {},
            "delivery": {},
            "preferences": {},
        })
        self.app_config = load_json(APP_CONFIG_PATH, {})
        self.site_memory = load_json(SITE_MEMORY_PATH, {})

        for key, default in [
            ("sites", []), ("accounts", {}), ("cards", []),
            ("site_card_mapping", {}), ("delivery", {}), ("preferences", {}),
        ]:
            if key not in self.user_memory:
                self.user_memory[key] = default

        self._build_ui()

    def _build_ui(self):
        header = ctk.CTkFrame(self, height=60, fg_color=COLORS["bg_dark"])
        header.pack(fill="x", padx=0, pady=0)
        header.pack_propagate(False)
        ctk.CTkLabel(
            header, text="AI 매입 비서  설정",
            font=FONT_TITLE_BOLD, text_color=COLORS["accent"],
        ).pack(side="left", padx=20, pady=10)
        ctk.CTkLabel(
            header, text="v3.0  |  Phase 3",
            font=FONT_SMALL_NORMAL, text_color=COLORS["text_muted"],
        ).pack(side="right", padx=20)

        self.tabview = ctk.CTkTabview(self, fg_color=COLORS["bg_dark"])
        self.tabview.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # ttk 전역 폰트 (튜플로 전달해야 공백 있는 폰트명 처리됨)
        style = ttk.Style()
        style.configure(".", font=(FONT_FAMILY, FONT_SIZE))
        style.configure("TLabel", font=(FONT_FAMILY, FONT_SIZE))
        style.configure("TButton", font=(FONT_FAMILY, FONT_SIZE))

        tab_names = [
            "대시보드", "구매처 관리", "계정 관리", "결제 / 카드",
            "배송 정보", "구글 시트", "AI 설정", "구매 이력", "학습 데이터",
        ]
        tabs = {}
        for name in tab_names:
            tabs[name] = self.tabview.add(name)

        self._build_dashboard(tabs["대시보드"])
        self._build_sites(tabs["구매처 관리"])
        self._build_accounts(tabs["계정 관리"])
        self._build_payment(tabs["결제 / 카드"])
        self._build_delivery(tabs["배송 정보"])
        self._build_sheets(tabs["구글 시트"])
        self._build_ai_settings(tabs["AI 설정"])
        self._build_history(tabs["구매 이력"])
        self._build_site_memory_viewer(tabs["학습 데이터"])

    # ──────────────────────────────────────────────
    # 탭 1: 대시보드 (API 키 + 시작 버튼 + 실시간 로그)
    # ──────────────────────────────────────────────
    def _build_dashboard(self, parent):
        # ── 상단: API 키 입력 영역 ──
        api_frame = ctk.CTkFrame(parent, fg_color=COLORS["bg_card"], corner_radius=8)
        api_frame.pack(fill="x", padx=15, pady=(10, 8))

        api_title_row = ctk.CTkFrame(api_frame, fg_color="transparent")
        api_title_row.pack(fill="x", padx=15, pady=(10, 5))
        ctk.CTkLabel(
            api_title_row, text="API 설정",
            font=FONT_BOLD, text_color=COLORS["accent"],
        ).pack(side="left")

        row1 = ctk.CTkFrame(api_frame, fg_color="transparent")
        row1.pack(fill="x", padx=15, pady=(0, 5))

        ctk.CTkLabel(
            row1, text="Gemini API Key:", font=FONT_DEFAULT,
            width=140, anchor="e",
        ).pack(side="left", padx=(0, 8))

        self.gemini_api_var = ctk.StringVar(
            value=self.app_config.get("gemini_api_key", ""),
        )
        self.gemini_api_entry = ctk.CTkEntry(
            row1, textvariable=self.gemini_api_var,
            font=FONT_DEFAULT, show="●",
            placeholder_text="AIzaSy... 형식의 Gemini API 키 입력",
        )
        self.gemini_api_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.api_show_btn = ctk.CTkButton(
            row1, text="보기", width=50, font=FONT_SMALL_NORMAL,
            fg_color=COLORS["bg_input"],
            command=self._toggle_api_visibility,
        )
        self.api_show_btn.pack(side="left", padx=(0, 5))
        self._api_visible = False

        row2 = ctk.CTkFrame(api_frame, fg_color="transparent")
        row2.pack(fill="x", padx=15, pady=(0, 5))

        ctk.CTkLabel(
            row2, text="모델:", font=FONT_DEFAULT,
            width=140, anchor="e",
        ).pack(side="left", padx=(0, 8))

        self.model_var = ctk.StringVar(
            value=self.app_config.get(
                "gemini_model",
                "gemini-2.5-flash-native-audio-preview-12-2025",
            ),
        )
        model_combo = ctk.CTkComboBox(
            row2, variable=self.model_var, width=420, font=FONT_DEFAULT,
            values=[
                "gemini-2.5-flash-native-audio-preview-12-2025",
                "gemini-2.0-flash-live-001",
                "gemini-2.5-flash-preview-native-audio-dialog",
            ],
        )
        model_combo.pack(side="left", padx=(0, 5))

        row3 = ctk.CTkFrame(api_frame, fg_color="transparent")
        row3.pack(fill="x", padx=15, pady=(0, 10))

        ctk.CTkLabel(
            row3, text="음성:", font=FONT_DEFAULT,
            width=140, anchor="e",
        ).pack(side="left", padx=(0, 8))

        self.voice_var = ctk.StringVar(
            value=self.app_config.get("voice", "Kore"),
        )
        voice_combo = ctk.CTkComboBox(
            row3, variable=self.voice_var, width=200, font=FONT_DEFAULT,
            values=["Kore", "Aoede", "Charon", "Fenrir", "Puck", "Leda"],
        )
        voice_combo.pack(side="left", padx=(0, 15))

        ctk.CTkLabel(
            row3, text="언어:", font=FONT_DEFAULT,
        ).pack(side="left", padx=(0, 5))

        self.lang_var = ctk.StringVar(
            value=self.app_config.get("language_code", "ko-KR"),
        )
        lang_combo = ctk.CTkComboBox(
            row3, variable=self.lang_var, width=120, font=FONT_DEFAULT,
            values=["ko-KR", "en-US", "ja-JP", "zh-CN"],
        )
        lang_combo.pack(side="left")

        ctk.CTkButton(
            row3, text="설정 저장", width=90, font=FONT_BOLD,
            fg_color=COLORS["accent_blue"],
            command=self._save_api_config,
        ).pack(side="right", padx=5)

        # ── 중단: 시작/중지 버튼 영역 ──
        control_frame = ctk.CTkFrame(parent, fg_color="transparent")
        control_frame.pack(fill="x", padx=15, pady=(0, 8))

        self.start_btn = ctk.CTkButton(
            control_frame, text="▶  AI 비서 시작",
            font=(FONT_FAMILY, 18, "bold"), height=50,
            fg_color=COLORS["accent_green"],
            hover_color="#00d2a0",
            command=self._start_assistant,
        )
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.stop_btn = ctk.CTkButton(
            control_frame, text="■  중지",
            font=(FONT_FAMILY, 18, "bold"), height=50,
            width=140,
            fg_color=COLORS["danger"],
            hover_color="#ff4757",
            state="disabled",
            command=self._stop_assistant,
        )
        self.stop_btn.pack(side="left", padx=(5, 0))

        status_frame = ctk.CTkFrame(parent, fg_color=COLORS["bg_card"], corner_radius=6, height=32)
        status_frame.pack(fill="x", padx=15, pady=(0, 5))
        status_frame.pack_propagate(False)

        self.status_dot = ctk.CTkLabel(
            status_frame, text="●", font=(FONT_FAMILY, 14),
            text_color=COLORS["danger"], width=20,
        )
        self.status_dot.pack(side="left", padx=(10, 5))

        self.status_label = ctk.CTkLabel(
            status_frame, text="대기 중 — API 키를 입력하고 시작 버튼을 누르세요",
            font=FONT_DEFAULT, text_color=COLORS["text_secondary"],
        )
        self.status_label.pack(side="left")

        self.session_timer = ctk.CTkLabel(
            status_frame, text="",
            font=FONT_SMALL_NORMAL, text_color=COLORS["text_muted"],
        )
        self.session_timer.pack(side="right", padx=10)

        # ── 하단: 실시간 로그 ──
        ctk.CTkLabel(
            parent, text="실시간 로그",
            font=FONT_BOLD, text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=15, pady=(5, 3))

        self.log_text = ctk.CTkTextbox(
            parent, font=FONT_LOG, fg_color="#0d1117",
            text_color="#c9d1d9", corner_radius=8, wrap="word",
        )
        self.log_text.pack(fill="both", expand=True, padx=15, pady=(0, 5))

        btn_frame = ctk.CTkFrame(parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=15, pady=(0, 8))
        ctk.CTkButton(
            btn_frame, text="로그 지우기", width=100,
            font=FONT_DEFAULT, fg_color=COLORS["danger"],
            command=lambda: self.log_text.delete("0.0", "end"),
        ).pack(side="right")

        self._assistant_process = None
        self._session_start_time = None

    def _toggle_api_visibility(self):
        self._api_visible = not self._api_visible
        if self._api_visible:
            self.gemini_api_entry.configure(show="")
            self.api_show_btn.configure(text="숨김")
        else:
            self.gemini_api_entry.configure(show="●")
            self.api_show_btn.configure(text="보기")

    def _save_api_config(self):
        api_key = self.gemini_api_var.get().strip()
        if not api_key:
            messagebox.showwarning("입력 오류", "Gemini API 키를 입력하세요.")
            return

        self.app_config["gemini_api_key"] = api_key
        self.app_config["gemini_model"] = self.model_var.get()
        self.app_config["voice"] = self.voice_var.get()
        self.app_config["language_code"] = self.lang_var.get()
        save_json(APP_CONFIG_PATH, self.app_config)

        env_path = str(BASE_DIR / "purchase_backend" / ".env")
        env_lines = []
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                env_lines = f.readlines()

        key_found = False
        new_lines = []
        for line in env_lines:
            if line.strip().startswith("GEMINI_API_KEY="):
                new_lines.append(f"GEMINI_API_KEY={api_key}\n")
                key_found = True
            else:
                new_lines.append(line)
        if not key_found:
            new_lines.append(f"GEMINI_API_KEY={api_key}\n")

        with open(env_path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)

        os.environ["GEMINI_API_KEY"] = api_key

        self.append_log(f"API 설정 저장됨 — 모델: {self.model_var.get()}, 음성: {self.voice_var.get()}")
        messagebox.showinfo("저장 완료", "API 설정이 저장되었습니다.")

    # ──────────── AI 비서 시작 (터미널 안 열림) ────────────
    def _start_assistant(self):
        api_key = self.gemini_api_var.get().strip()
        if not api_key:
            messagebox.showwarning("API 키 필요", "Gemini API 키를 먼저 입력하세요.")
            return

        self._save_api_config()

        self.append_log("AI 비서를 시작합니다...")
        self._update_status("연결 중...", COLORS["accent_yellow"])

        self.start_btn.configure(state="disabled", fg_color=COLORS["text_muted"])
        self.stop_btn.configure(state="normal")

        env = os.environ.copy()
        env["GEMINI_API_KEY"] = api_key
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"

        cwd = str(BASE_DIR)
        self._log_file_path = os.path.join(cwd, "coach_log.txt")

        try:
            with open(self._log_file_path, "w", encoding="utf-8") as f:
                f.write("")
        except Exception:
            pass

        api_key_escaped = api_key.replace("\\", "\\\\").replace('"', '\\"')
        cwd_escaped = cwd.replace("\\", "\\\\")
        log_path_escaped = self._log_file_path.replace("\\", "\\\\")

        wrapper_code = f'''import sys, os
os.environ["PYTHONUNBUFFERED"] = "1"
os.environ["PYTHONUTF8"] = "1"
os.environ["GEMINI_API_KEY"] = "{api_key_escaped}"
os.chdir(r"{cwd_escaped}")
log_path = r"{log_path_escaped}"

class TeeWriter:
    def __init__(self, log_file):
        self.log_file = log_file
    def write(self, text):
        if text:
            try:
                with open(self.log_file, "a", encoding="utf-8") as f:
                    f.write(text)
                    f.flush()
            except Exception:
                pass
        return len(text) if text else 0
    def flush(self):
        pass
    def reconfigure(self, **kwargs):
        pass
    def fileno(self):
        raise OSError("no fileno")
    @property
    def encoding(self):
        return "utf-8"

sys.stdout = TeeWriter(log_path)
sys.stderr = TeeWriter(log_path)

exec(open("coach.py", encoding="utf-8").read())
'''

        wrapper_path = os.path.join(cwd, "_coach_wrapper.py")
        with open(wrapper_path, "w", encoding="utf-8") as f:
            f.write(wrapper_code)

        popen_kwargs = {
            "args": ["python", "-u", wrapper_path],
            "env": env,
            "cwd": cwd,
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }

        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0  # SW_HIDE
            popen_kwargs["startupinfo"] = startupinfo
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        self._assistant_process = subprocess.Popen(**popen_kwargs)

        self._session_start_time = datetime.now()
        self._update_status("실행 중", COLORS["accent_green"])
        self._start_timer_update()

        self._log_watching = True
        self._log_position = 0
        threading.Thread(target=self._watch_log_file, daemon=True).start()

        def watch_process():
            self._assistant_process.wait()
            self._log_watching = False
            import time
            time.sleep(1)
            exit_code = self._assistant_process.returncode
            self.after(0, lambda: self.append_log(f"AI 비서 종료됨 (코드: {exit_code})"))
            self.after(0, self._on_assistant_stopped)

        threading.Thread(target=watch_process, daemon=True).start()

    def _watch_log_file(self):
        """coach_log.txt를 폴링하여 새 내용이 있으면 UI에 표시"""
        import time

        while getattr(self, "_log_watching", False):
            try:
                if os.path.exists(getattr(self, "_log_file_path", "")):
                    with open(self._log_file_path, "r", encoding="utf-8", errors="replace") as f:
                        f.seek(self._log_position)
                        new_data = f.read()
                        if new_data:
                            self._log_position = f.tell()
                            for line in new_data.splitlines():
                                line = line.strip()
                                if line:
                                    self.after(0, lambda l=line: self.append_log(l))
            except Exception:
                pass

            time.sleep(0.3)

    def _stop_assistant(self):
        self._log_watching = False

        if self._assistant_process and self._assistant_process.poll() is None:
            self.append_log("AI 비서를 중지합니다...")

            try:
                if os.name == "nt":
                    import signal
                    os.kill(self._assistant_process.pid, signal.CTRL_BREAK_EVENT)
            except Exception:
                pass

            def force_kill():
                try:
                    if self._assistant_process and self._assistant_process.poll() is None:
                        self._assistant_process.kill()
                        if os.name == "nt":
                            try:
                                subprocess.run(
                                    ["taskkill", "/F", "/T", "/PID", str(self._assistant_process.pid)],
                                    capture_output=True,
                                )
                            except Exception:
                                pass
                        self.after(0, lambda: self.append_log("강제 종료됨"))
                except Exception:
                    pass

            timer = threading.Timer(2.0, force_kill)
            timer.daemon = True
            timer.start()

    def _on_assistant_stopped(self):
        self._assistant_process = None
        self._session_start_time = None
        self._log_watching = False
        self.start_btn.configure(state="normal", fg_color=COLORS["accent_green"])
        self.stop_btn.configure(state="disabled")
        self._update_status("대기 중", COLORS["danger"])
        self.session_timer.configure(text="")

        try:
            cwd = str(BASE_DIR)
            wrapper_path = os.path.join(cwd, "_coach_wrapper.py")
            if os.path.exists(wrapper_path):
                os.remove(wrapper_path)
        except Exception:
            pass

    def _update_status(self, text, dot_color):
        self.status_dot.configure(text_color=dot_color)
        self.status_label.configure(text=text)

    def _start_timer_update(self):
        def update():
            if self._session_start_time and self._assistant_process:
                elapsed = datetime.now() - self._session_start_time
                mins, secs = divmod(int(elapsed.total_seconds()), 60)
                hours, mins = divmod(mins, 60)
                self.session_timer.configure(text=f"세션: {hours:02d}:{mins:02d}:{secs:02d}")
                self.after(1000, update)

        self.after(1000, update)

    def append_log(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{ts}] {msg}\n")
        self.log_text.see("end")

    def _build_sites(self, parent):
        ctk.CTkLabel(
            parent, text="등록된 구매처",
            font=FONT_BOLD, text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        self.sites_list_frame = ctk.CTkScrollableFrame(
            parent, fg_color=COLORS["bg_card"], corner_radius=8, height=280,
        )
        self.sites_list_frame.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        input_frame = ctk.CTkFrame(parent, fg_color=COLORS["bg_card"], corner_radius=8)
        input_frame.pack(fill="x", padx=15, pady=(0, 10))

        row1 = ctk.CTkFrame(input_frame, fg_color="transparent")
        row1.pack(fill="x", padx=10, pady=(10, 5))

        ctk.CTkLabel(row1, text="사이트 이름:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.site_name_entry = ctk.CTkEntry(
            row1, width=180, font=FONT_DEFAULT,
            placeholder_text="예: G마켓",
        )
        self.site_name_entry.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(row1, text="도메인:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.site_domain_entry = ctk.CTkEntry(
            row1, width=220, font=FONT_DEFAULT,
            placeholder_text="예: gmarket.co.kr",
        )
        self.site_domain_entry.pack(side="left", padx=(0, 10))

        row2 = ctk.CTkFrame(input_frame, fg_color="transparent")
        row2.pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(row2, text="URL 주소:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.site_url_entry = ctk.CTkEntry(
            row2, width=450, font=FONT_DEFAULT,
            placeholder_text="예: https://www.gmarket.co.kr  (수동 입력 가능)",
        )
        self.site_url_entry.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            row2, text="추가", width=80, font=FONT_BOLD,
            fg_color=COLORS["accent_green"],
            command=self._add_site,
        ).pack(side="right", padx=5)

        self._refresh_sites_list()

    def _add_site(self):
        name = self.site_name_entry.get().strip()
        domain = self.site_domain_entry.get().strip()
        url = self.site_url_entry.get().strip()

        if not name:
            messagebox.showwarning("입력 오류", "사이트 이름을 입력하세요.")
            return

        if url and not domain:
            from urllib.parse import urlparse
            parsed = urlparse(url if url.startswith("http") else "https://" + url)
            domain = parsed.netloc or url

        if not domain and not url:
            messagebox.showwarning("입력 오류", "도메인 또는 URL을 입력하세요.")
            return

        site_entry = {
            "name": name,
            "domain": domain,
            "url": url or (f"https://{domain}" if domain else ""),
            "added_at": datetime.now().isoformat(),
        }
        self.user_memory["sites"].append(site_entry)
        self._save_user_memory()
        self._refresh_sites_list()

        self.site_name_entry.delete(0, "end")
        self.site_domain_entry.delete(0, "end")
        self.site_url_entry.delete(0, "end")

    def _remove_site(self, idx):
        if 0 <= idx < len(self.user_memory["sites"]):
            self.user_memory["sites"].pop(idx)
            self._save_user_memory()
            self._refresh_sites_list()

    def _refresh_sites_list(self):
        for w in self.sites_list_frame.winfo_children():
            w.destroy()

        if not self.user_memory["sites"]:
            ctk.CTkLabel(
                self.sites_list_frame, text="등록된 구매처가 없습니다.",
                font=FONT_SMALL_NORMAL, text_color=COLORS["text_muted"],
            ).pack(pady=20)
            return

        for i, site in enumerate(self.user_memory["sites"]):
            row = ctk.CTkFrame(self.sites_list_frame, fg_color=COLORS["bg_input"], corner_radius=6, height=40)
            row.pack(fill="x", padx=5, pady=2)
            row.pack_propagate(False)

            ctk.CTkLabel(
                row, text=f"  {site.get('name', '?')}",
                font=FONT_BOLD, text_color=COLORS["accent_yellow"], width=140, anchor="w",
            ).pack(side="left", padx=(5, 0))

            ctk.CTkLabel(
                row, text=site.get("domain", ""),
                font=FONT_SMALL_NORMAL, text_color=COLORS["text_secondary"], width=200, anchor="w",
            ).pack(side="left")

            url_text = site.get("url", "")
            url_label = ctk.CTkLabel(
                row, text=url_text,
                font=FONT_SMALL_NORMAL, text_color=COLORS["link"], anchor="w", cursor="hand2",
            )
            url_label.pack(side="left", fill="x", expand=True)
            if url_text:
                url_label.bind("<Button-1>", lambda e, u=url_text: webbrowser.open(u))

            ctk.CTkButton(
                row, text="삭제", width=50, height=28,
                font=FONT_SMALL_NORMAL, fg_color=COLORS["danger"],
                command=lambda idx=i: self._remove_site(idx),
            ).pack(side="right", padx=5)

    def _build_accounts(self, parent):
        ctk.CTkLabel(
            parent, text="사이트별 로그인 계정",
            font=FONT_BOLD, text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        self.accounts_frame = ctk.CTkScrollableFrame(
            parent, fg_color=COLORS["bg_card"], corner_radius=8, height=250,
        )
        self.accounts_frame.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        input_frame = ctk.CTkFrame(parent, fg_color=COLORS["bg_card"], corner_radius=8)
        input_frame.pack(fill="x", padx=15, pady=(0, 10))

        row = ctk.CTkFrame(input_frame, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=10)

        ctk.CTkLabel(row, text="사이트:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.acc_site_entry = ctk.CTkEntry(row, width=130, font=FONT_DEFAULT, placeholder_text="G마켓")
        self.acc_site_entry.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(row, text="아이디:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.acc_id_entry = ctk.CTkEntry(row, width=150, font=FONT_DEFAULT)
        self.acc_id_entry.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(row, text="비밀번호:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.acc_pw_entry = ctk.CTkEntry(row, width=150, font=FONT_DEFAULT, show="●")
        self.acc_pw_entry.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            row, text="저장", width=70, font=FONT_BOLD,
            fg_color=COLORS["accent_green"],
            command=self._save_account,
        ).pack(side="right")

        self._refresh_accounts()

    def _save_account(self):
        site = self.acc_site_entry.get().strip()
        uid = self.acc_id_entry.get().strip()
        pw = self.acc_pw_entry.get().strip()
        if not site or not uid:
            messagebox.showwarning("입력 오류", "사이트와 아이디를 입력하세요.")
            return
        self.user_memory["accounts"][site] = {"id": uid, "pw": pw}
        self._save_user_memory()
        self._refresh_accounts()
        self.acc_site_entry.delete(0, "end")
        self.acc_id_entry.delete(0, "end")
        self.acc_pw_entry.delete(0, "end")

    def _refresh_accounts(self):
        for w in self.accounts_frame.winfo_children():
            w.destroy()
        accounts = self.user_memory.get("accounts", {})
        if not accounts:
            ctk.CTkLabel(
                self.accounts_frame, text="등록된 계정이 없습니다.",
                font=FONT_SMALL_NORMAL, text_color=COLORS["text_muted"],
            ).pack(pady=20)
            return
        for site, cred in accounts.items():
            row = ctk.CTkFrame(self.accounts_frame, fg_color=COLORS["bg_input"], corner_radius=6, height=38)
            row.pack(fill="x", padx=5, pady=2)
            row.pack_propagate(False)
            ctk.CTkLabel(row, text=f"  {site}", font=FONT_BOLD, text_color=COLORS["accent_yellow"], width=140, anchor="w").pack(side="left", padx=(5, 0))
            ctk.CTkLabel(row, text=cred.get("id", ""), font=FONT_DEFAULT, text_color=COLORS["text_secondary"], width=180, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text="●●●●●●", font=FONT_DEFAULT, text_color=COLORS["text_muted"]).pack(side="left")
            ctk.CTkButton(
                row, text="삭제", width=50, height=26, font=FONT_SMALL_NORMAL,
                fg_color=COLORS["danger"],
                command=lambda s=site: self._remove_account(s),
            ).pack(side="right", padx=5)

    def _remove_account(self, site):
        self.user_memory["accounts"].pop(site, None)
        self._save_user_memory()
        self._refresh_accounts()

    def _build_payment(self, parent):
        ctk.CTkLabel(
            parent, text="등록된 결제 카드",
            font=FONT_BOLD, text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        self.cards_frame = ctk.CTkScrollableFrame(
            parent, fg_color=COLORS["bg_card"], corner_radius=8, height=160,
        )
        self.cards_frame.pack(fill="x", padx=15, pady=(0, 10))

        card_input = ctk.CTkFrame(parent, fg_color=COLORS["bg_card"], corner_radius=8)
        card_input.pack(fill="x", padx=15, pady=(0, 10))

        r1 = ctk.CTkFrame(card_input, fg_color="transparent")
        r1.pack(fill="x", padx=10, pady=(10, 5))

        ctk.CTkLabel(r1, text="카드사:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.card_company = ctk.CTkEntry(r1, width=120, font=FONT_DEFAULT, placeholder_text="삼성카드")
        self.card_company.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(r1, text="별칭:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.card_alias = ctk.CTkEntry(r1, width=120, font=FONT_DEFAULT, placeholder_text="생활비 카드")
        self.card_alias.pack(side="left", padx=(0, 10))

        r2 = ctk.CTkFrame(card_input, fg_color="transparent")
        r2.pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(r2, text="카드번호:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.card_num_entries = []
        for i in range(4):
            e = ctk.CTkEntry(
                r2, width=80, font=(FONT_FAMILY, FONT_SIZE), justify="center",
                placeholder_text="0000",
            )
            e.pack(side="left", padx=(0, 3))
            self.card_num_entries.append(e)
            if i < 3:
                ctk.CTkLabel(r2, text="-", font=FONT_DEFAULT, text_color=COLORS["text_muted"]).pack(side="left", padx=2)

        ctk.CTkButton(
            r2, text="카드 추가", width=100, font=FONT_BOLD,
            fg_color=COLORS["accent_green"],
            command=self._add_card,
        ).pack(side="right", padx=5)

        ctk.CTkLabel(
            parent, text="사이트별 결제 카드 지정",
            font=FONT_BOLD, text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=15, pady=(5, 5))

        info_label = ctk.CTkLabel(
            parent,
            text='음성으로 "G마켓은 삼성카드로 결제해" 라고 말하면 자동 매핑됩니다.\n아래에서 수동으로도 지정할 수 있습니다.',
            font=FONT_SMALL_NORMAL, text_color=COLORS["text_secondary"], justify="left",
        )
        info_label.pack(anchor="w", padx=15, pady=(0, 5))

        self.mapping_frame = ctk.CTkScrollableFrame(
            parent, fg_color=COLORS["bg_card"], corner_radius=8, height=140,
        )
        self.mapping_frame.pack(fill="x", padx=15, pady=(0, 10))

        self._refresh_cards()
        self._refresh_card_mapping()

    def _add_card(self):
        company = self.card_company.get().strip()
        alias = self.card_alias.get().strip()
        parts = [e.get().strip() for e in self.card_num_entries]

        if not company:
            messagebox.showwarning("입력 오류", "카드사를 입력하세요.")
            return
        if not all(len(p) == 4 and p.isdigit() for p in parts):
            messagebox.showwarning("입력 오류", "카드번호 16자리를 정확히 입력하세요. (각 4자리)")
            return

        full_number = "-".join(parts)
        card = {
            "company": company,
            "number": full_number,
            "alias": alias or f"{company} ({parts[0]}...{parts[3]})",
            "added_at": datetime.now().isoformat(),
        }
        self.user_memory["cards"].append(card)
        self._save_user_memory()
        self._refresh_cards()
        self._refresh_card_mapping()

        self.card_company.delete(0, "end")
        self.card_alias.delete(0, "end")
        for e in self.card_num_entries:
            e.delete(0, "end")

    def _remove_card(self, idx):
        if 0 <= idx < len(self.user_memory["cards"]):
            removed = self.user_memory["cards"].pop(idx)
            alias = removed.get("alias", "")
            mapping = self.user_memory.get("site_card_mapping", {})
            for site in list(mapping.keys()):
                if mapping[site] == alias:
                    del mapping[site]
            self._save_user_memory()
            self._refresh_cards()
            self._refresh_card_mapping()

    def _refresh_cards(self):
        for w in self.cards_frame.winfo_children():
            w.destroy()

        cards = self.user_memory.get("cards", [])
        if not cards:
            ctk.CTkLabel(
                self.cards_frame, text="등록된 카드가 없습니다.",
                font=FONT_SMALL_NORMAL, text_color=COLORS["text_muted"],
            ).pack(pady=15)
            return

        for i, card in enumerate(cards):
            row = ctk.CTkFrame(self.cards_frame, fg_color=COLORS["bg_input"], corner_radius=6, height=38)
            row.pack(fill="x", padx=5, pady=2)
            row.pack_propagate(False)

            num = card.get("number", "")
            parts = num.split("-")
            masked = f"{parts[0]}-****-****-{parts[3]}" if len(parts) == 4 else num

            ctk.CTkLabel(
                row, text=f"  {card.get('company', '')}",
                font=FONT_BOLD, text_color=COLORS["accent_yellow"], width=100, anchor="w",
            ).pack(side="left", padx=(5, 0))
            ctk.CTkLabel(
                row, text=masked,
                font=(FONT_FAMILY, FONT_SIZE), text_color=COLORS["text_primary"], width=200, anchor="w",
            ).pack(side="left")
            ctk.CTkLabel(
                row, text=card.get("alias", ""),
                font=FONT_SMALL_NORMAL, text_color=COLORS["text_secondary"], anchor="w",
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                row, text="삭제", width=50, height=26,
                font=FONT_SMALL_NORMAL, fg_color=COLORS["danger"],
                command=lambda idx=i: self._remove_card(idx),
            ).pack(side="right", padx=5)

    def _refresh_card_mapping(self):
        for w in self.mapping_frame.winfo_children():
            w.destroy()

        sites = self.user_memory.get("sites", [])
        cards = self.user_memory.get("cards", [])
        mapping = self.user_memory.get("site_card_mapping", {})

        if not sites:
            ctk.CTkLabel(
                self.mapping_frame, text="먼저 '구매처 관리' 탭에서 사이트를 등록하세요.",
                font=FONT_SMALL_NORMAL, text_color=COLORS["text_muted"],
            ).pack(pady=15)
            return

        card_aliases = ["미지정"] + [c.get("alias", "카드") for c in cards]

        for site in sites:
            site_name = site.get("name", "?")
            row = ctk.CTkFrame(self.mapping_frame, fg_color=COLORS["bg_input"], corner_radius=6, height=38)
            row.pack(fill="x", padx=5, pady=2)
            row.pack_propagate(False)

            ctk.CTkLabel(
                row, text=f"  {site_name}",
                font=FONT_BOLD, text_color=COLORS["accent_yellow"], width=140, anchor="w",
            ).pack(side="left", padx=(5, 10))

            ctk.CTkLabel(row, text="→", font=FONT_DEFAULT, text_color=COLORS["text_muted"]).pack(side="left", padx=5)

            current = mapping.get(site_name, "미지정")
            var = ctk.StringVar(value=current)
            combo = ctk.CTkComboBox(
                row, values=card_aliases, variable=var,
                width=200, font=FONT_DEFAULT,
                command=lambda val, sn=site_name: self._set_site_card(sn, val),
            )
            combo.pack(side="left", padx=5)

    def _set_site_card(self, site_name, card_alias):
        if card_alias == "미지정":
            self.user_memory["site_card_mapping"].pop(site_name, None)
        else:
            self.user_memory["site_card_mapping"][site_name] = card_alias
        self._save_user_memory()

    def _build_delivery(self, parent):
        ctk.CTkLabel(
            parent, text="기본 배송 정보",
            font=FONT_BOLD, text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        form = ctk.CTkFrame(parent, fg_color=COLORS["bg_card"], corner_radius=8)
        form.pack(fill="x", padx=15, pady=(0, 10))

        delivery = self.user_memory.get("delivery", {})
        self.delivery_vars = {}
        fields = [
            ("name", "수령인 이름", "홍길동"),
            ("phone", "연락처", "010-1234-5678"),
            ("zipcode", "우편번호", "12345"),
            ("address", "기본 주소", "서울특별시 강남구 ..."),
            ("address_detail", "상세 주소", "101동 202호"),
            ("memo", "배송 메모", "문 앞에 놓아주세요"),
        ]
        for key, label, ph in fields:
            row = ctk.CTkFrame(form, fg_color="transparent")
            row.pack(fill="x", padx=15, pady=5)
            ctk.CTkLabel(row, text=f"{label}:", font=FONT_DEFAULT, width=120, anchor="e").pack(side="left", padx=(0, 10))
            var = ctk.StringVar(value=delivery.get(key, ""))
            entry = ctk.CTkEntry(row, textvariable=var, font=FONT_DEFAULT, placeholder_text=ph)
            entry.pack(side="left", fill="x", expand=True)
            self.delivery_vars[key] = var

        ctk.CTkButton(
            form, text="배송 정보 저장", font=FONT_BOLD,
            fg_color=COLORS["accent_green"],
            command=self._save_delivery,
        ).pack(pady=10)

    def _save_delivery(self):
        self.user_memory["delivery"] = {k: v.get() for k, v in self.delivery_vars.items()}
        self._save_user_memory()
        messagebox.showinfo("저장 완료", "배송 정보가 저장되었습니다.")

    def _build_sheets(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=5, pady=5)

        ctk.CTkLabel(
            scroll, text="Google Sheets 연동 설정 가이드",
            font=FONT_TITLE_BOLD, text_color=COLORS["accent"],
        ).pack(anchor="w", padx=10, pady=(10, 15))

        steps = [
            {
                "title": "1단계: Google Cloud 프로젝트 생성",
                "desc": "Google Cloud Console에 접속하여 새 프로젝트를 생성합니다.\n프로젝트 이름은 자유롭게 입력하세요 (예: ai-purchase-assistant).",
                "url": "https://console.cloud.google.com/projectcreate",
                "url_text": "Google Cloud Console → 프로젝트 생성 페이지 열기",
            },
            {
                "title": "2단계: Google Sheets API 활성화",
                "desc": "API 라이브러리에서 'Google Sheets API'를 검색하고 '사용' 버튼을 클릭합니다.\n같은 방법으로 'Google Drive API'도 활성화하세요.",
                "url": "https://console.cloud.google.com/apis/library/sheets.googleapis.com",
                "url_text": "Sheets API 활성화 페이지 열기",
            },
            {
                "title": "3단계: 서비스 계정 생성 + JSON 키 다운로드",
                "desc": '① "사용자 인증 정보" → "사용자 인증 정보 만들기" → "서비스 계정"을 선택합니다.\n'
                        '② 이름을 입력하고 (예: sheet-writer) "만들기"를 클릭합니다.\n'
                        '③ 역할은 "편집자(Editor)"를 선택합니다.\n'
                        '④ 생성된 서비스 계정을 클릭 → "키" 탭 → "키 추가" → "새 키 만들기" → JSON → 다운로드\n'
                        '⑤ 다운로드된 JSON 파일의 이름을 service_account.json으로 변경합니다.',
                "url": "https://console.cloud.google.com/iam-admin/serviceaccounts/create",
                "url_text": "서비스 계정 생성 페이지 열기",
            },
            {
                "title": "4단계: JSON 파일 배치",
                "desc": "service_account.json 파일을 이 프로그램의 purchase_backend 폴더에 넣습니다.\n"
                        f"경로: {BASE_DIR / 'purchase_backend' / 'service_account.json'}",
                "url": None,
                "url_text": None,
            },
            {
                "title": "5단계: Google 스프레드시트 공유",
                "desc": '① Google 스프레드시트를 새로 만듭니다 (또는 기존 시트 사용).\n'
                        '② service_account.json 파일을 열어 "client_email" 값을 복사합니다.\n'
                        '   (예: sheet-writer@프로젝트ID.iam.gserviceaccount.com)\n'
                        '③ 스프레드시트 → "공유" → 위 이메일 주소를 "편집자"로 추가합니다.\n'
                        '④ 아래에 스프레드시트 ID를 입력하세요.',
                "url": "https://sheets.new",
                "url_text": "새 Google 스프레드시트 만들기",
            },
        ]

        for step in steps:
            frame = ctk.CTkFrame(scroll, fg_color=COLORS["bg_card"], corner_radius=8)
            frame.pack(fill="x", padx=10, pady=(0, 10))

            ctk.CTkLabel(
                frame, text=step["title"],
                font=FONT_BOLD, text_color=COLORS["accent_blue"],
            ).pack(anchor="w", padx=15, pady=(10, 3))

            ctk.CTkLabel(
                frame, text=step["desc"],
                font=FONT_DEFAULT, text_color=COLORS["text_primary"],
                justify="left", wraplength=900,
            ).pack(anchor="w", padx=15, pady=(0, 5))

            if step.get("url"):
                link = ctk.CTkLabel(
                    frame, text=f"🔗 {step['url_text']}",
                    font=(FONT_FAMILY, FONT_SIZE, "underline"),
                    text_color=COLORS["link"], cursor="hand2",
                )
                link.pack(anchor="w", padx=15, pady=(0, 10))
                link.bind("<Button-1>", lambda e, u=step["url"]: webbrowser.open(u))

        config_frame = ctk.CTkFrame(scroll, fg_color=COLORS["bg_card"], corner_radius=8)
        config_frame.pack(fill="x", padx=10, pady=(5, 10))

        ctk.CTkLabel(
            config_frame, text="연동 설정",
            font=FONT_BOLD, text_color=COLORS["accent"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        r1 = ctk.CTkFrame(config_frame, fg_color="transparent")
        r1.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(r1, text="스프레드시트 ID:", font=FONT_DEFAULT, width=140, anchor="e").pack(side="left", padx=(0, 5))
        self.sheet_id_entry = ctk.CTkEntry(
            r1, font=FONT_DEFAULT,
            placeholder_text="URL에서 /d/ 와 /edit 사이의 긴 문자열",
        )
        self.sheet_id_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        current_sheet_id = self.app_config.get("google_sheet_id", "")
        if current_sheet_id:
            self.sheet_id_entry.insert(0, current_sheet_id)

        r2 = ctk.CTkFrame(config_frame, fg_color="transparent")
        r2.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(r2, text="워크시트 이름:", font=FONT_DEFAULT, width=140, anchor="e").pack(side="left", padx=(0, 5))
        self.sheet_name_entry = ctk.CTkEntry(
            r2, font=FONT_DEFAULT, width=200,
            placeholder_text="Sheet1",
        )
        self.sheet_name_entry.pack(side="left")
        current_sheet_name = self.app_config.get("google_sheet_name", "Sheet1")
        self.sheet_name_entry.insert(0, current_sheet_name)

        r3 = ctk.CTkFrame(config_frame, fg_color="transparent")
        r3.pack(fill="x", padx=15, pady=(5, 10))

        sa_path = BASE_DIR / "purchase_backend" / "service_account.json"
        sa_exists = sa_path.exists()
        status_text = "service_account.json 감지됨" if sa_exists else "service_account.json 없음 — 위 가이드를 따라주세요"
        status_color = COLORS["success"] if sa_exists else COLORS["warning"]

        ctk.CTkLabel(
            r3, text=f"상태: {status_text}",
            font=FONT_DEFAULT, text_color=status_color,
        ).pack(side="left")

        ctk.CTkButton(
            r3, text="설정 저장", width=100, font=FONT_BOLD,
            fg_color=COLORS["accent_green"],
            command=self._save_sheet_config,
        ).pack(side="right")

    def _save_sheet_config(self):
        self.app_config["google_sheet_id"] = self.sheet_id_entry.get().strip()
        self.app_config["google_sheet_name"] = self.sheet_name_entry.get().strip() or "Sheet1"
        save_json(APP_CONFIG_PATH, self.app_config)
        messagebox.showinfo("저장 완료", "구글 시트 설정이 저장되었습니다.")

    # ──────────────────────────────────────────────
    # 탭 7: AI 설정 (마이크 선택 추가)
    # ──────────────────────────────────────────────
    def _build_ai_settings(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=5, pady=5)

        mic_frame = ctk.CTkFrame(scroll, fg_color=COLORS["bg_card"], corner_radius=8)
        mic_frame.pack(fill="x", padx=10, pady=(10, 10))

        ctk.CTkLabel(
            mic_frame, text="마이크 장치",
            font=FONT_BOLD, text_color=COLORS["accent"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        mic_row = ctk.CTkFrame(mic_frame, fg_color="transparent")
        mic_row.pack(fill="x", padx=15, pady=(0, 5))

        mic_list = self._get_microphone_list()
        mic_names = [f"[{m['index']}] {m['name']}" for m in mic_list] if mic_list else ["(마이크를 찾을 수 없음)"]

        ctk.CTkLabel(mic_row, text="입력 장치:", font=FONT_DEFAULT, width=100, anchor="e").pack(side="left", padx=(0, 8))

        saved_mic = self.app_config.get("mic_device_name", "")
        self.mic_var = ctk.StringVar(value=saved_mic if saved_mic in mic_names else (mic_names[0] if mic_names else ""))
        self.mic_combo = ctk.CTkComboBox(
            mic_row, variable=self.mic_var, values=mic_names,
            width=450, font=FONT_DEFAULT,
        )
        self.mic_combo.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            mic_row, text="새로고침", width=80, font=FONT_SMALL_NORMAL,
            fg_color=COLORS["accent_blue"],
            command=self._refresh_mic_list,
        ).pack(side="left")

        test_row = ctk.CTkFrame(mic_frame, fg_color="transparent")
        test_row.pack(fill="x", padx=15, pady=(0, 10))

        ctk.CTkButton(
            test_row, text="마이크 테스트 (3초)", width=160, font=FONT_DEFAULT,
            fg_color=COLORS["accent_green"],
            command=self._test_microphone,
        ).pack(side="left")

        self.mic_test_label = ctk.CTkLabel(
            test_row, text="",
            font=FONT_DEFAULT, text_color=COLORS["text_secondary"],
        )
        self.mic_test_label.pack(side="left", padx=15)

        spk_frame = ctk.CTkFrame(scroll, fg_color=COLORS["bg_card"], corner_radius=8)
        spk_frame.pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(
            spk_frame, text="스피커 장치",
            font=FONT_BOLD, text_color=COLORS["accent"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        spk_row = ctk.CTkFrame(spk_frame, fg_color="transparent")
        spk_row.pack(fill="x", padx=15, pady=(0, 10))

        spk_list = self._get_speaker_list()
        spk_names = [f"[{s['index']}] {s['name']}" for s in spk_list] if spk_list else ["(스피커를 찾을 수 없음)"]

        ctk.CTkLabel(spk_row, text="출력 장치:", font=FONT_DEFAULT, width=100, anchor="e").pack(side="left", padx=(0, 8))

        saved_spk = self.app_config.get("spk_device_name", "")
        self.spk_var = ctk.StringVar(value=saved_spk if saved_spk in spk_names else (spk_names[0] if spk_names else ""))
        self.spk_combo = ctk.CTkComboBox(
            spk_row, variable=self.spk_var, values=spk_names,
            width=450, font=FONT_DEFAULT,
        )
        self.spk_combo.pack(side="left", padx=(0, 10))

        param_frame = ctk.CTkFrame(scroll, fg_color=COLORS["bg_card"], corner_radius=8)
        param_frame.pack(fill="x", padx=10, pady=(0, 10))

        ctk.CTkLabel(
            param_frame, text="AI 파라미터",
            font=FONT_BOLD, text_color=COLORS["accent"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        prefs = self.user_memory.get("preferences", {})
        self.pref_vars = {}
        fields = [
            ("target_volume", "마이크 볼륨 (0.0~1.0)", "0.15"),
            ("max_gain", "최대 게인", "10.0"),
            ("silence_ms", "무음 판정 (ms)", "400"),
        ]
        for key, label, default in fields:
            row = ctk.CTkFrame(param_frame, fg_color="transparent")
            row.pack(fill="x", padx=15, pady=4)
            ctk.CTkLabel(row, text=f"{label}:", font=FONT_DEFAULT, width=180, anchor="e").pack(side="left", padx=(0, 10))
            var = ctk.StringVar(value=prefs.get(key, default))
            entry = ctk.CTkEntry(row, textvariable=var, font=FONT_DEFAULT, width=200)
            entry.pack(side="left")
            self.pref_vars[key] = var

        ctk.CTkButton(
            param_frame, text="전체 설정 저장", font=FONT_BOLD,
            fg_color=COLORS["accent_green"],
            command=self._save_ai_settings,
        ).pack(pady=10)

    def _get_microphone_list(self):
        try:
            import pyaudio
            pa = pyaudio.PyAudio()
            mics = []
            for i in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(i)
                if info.get("maxInputChannels", 0) > 0:
                    name = info.get("name", f"Device {i}")
                    try:
                        name = name.encode("cp949").decode("cp949")
                    except Exception:
                        pass
                    mics.append({"index": i, "name": name})
            pa.terminate()
            return mics
        except ImportError:
            return [{"index": 0, "name": "pyaudio 미설치 — pip install pyaudio"}]
        except Exception as e:
            return [{"index": 0, "name": f"오류: {e}"}]

    def _get_speaker_list(self):
        try:
            import pyaudio
            pa = pyaudio.PyAudio()
            spks = []
            for i in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(i)
                if info.get("maxOutputChannels", 0) > 0:
                    name = info.get("name", f"Device {i}")
                    try:
                        name = name.encode("cp949").decode("cp949")
                    except Exception:
                        pass
                    spks.append({"index": i, "name": name})
            pa.terminate()
            return spks
        except ImportError:
            return [{"index": 0, "name": "pyaudio 미설치"}]
        except Exception as e:
            return [{"index": 0, "name": f"오류: {e}"}]

    def _refresh_mic_list(self):
        mic_list = self._get_microphone_list()
        mic_names = [f"[{m['index']}] {m['name']}" for m in mic_list] if mic_list else ["(없음)"]
        self.mic_combo.configure(values=mic_names)

    def _test_microphone(self):
        self.mic_test_label.configure(text="녹음 중... (3초)", text_color=COLORS["accent_yellow"])

        def do_test():
            try:
                import pyaudio
                import struct

                mic_text = self.mic_var.get()
                mic_idx = None
                if mic_text.startswith("["):
                    try:
                        mic_idx = int(mic_text.split("]")[0].replace("[", ""))
                    except ValueError:
                        mic_idx = None

                pa = pyaudio.PyAudio()
                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=16000,
                    input=True,
                    input_device_index=mic_idx,
                    frames_per_buffer=1024,
                )

                max_vol = 0.0
                duration = 3
                for _ in range(int(16000 / 1024 * duration)):
                    data = stream.read(1024, exception_on_overflow=False)
                    samples = struct.unpack(f"<{len(data)//2}h", data)
                    if samples:
                        peak = max(abs(s) for s in samples) / 32768.0
                        if peak > max_vol:
                            max_vol = peak

                stream.stop_stream()
                stream.close()
                pa.terminate()

                if max_vol > 0.01:
                    result = f"감지됨  최대 볼륨: {max_vol:.4f}"
                    color = COLORS["success"]
                elif max_vol > 0.001:
                    result = f"약한 입력  볼륨: {max_vol:.4f} — 마이크를 가까이 하세요"
                    color = COLORS["warning"]
                else:
                    result = f"소리 없음  볼륨: {max_vol:.6f} — 마이크가 올바른지 확인하세요"
                    color = COLORS["danger"]

                self.after(0, lambda: self.mic_test_label.configure(text=result, text_color=color))

            except Exception as e:
                self.after(0, lambda err=str(e): self.mic_test_label.configure(text=f"테스트 실패: {err}", text_color=COLORS["danger"]))

        threading.Thread(target=do_test, daemon=True).start()

    def _save_ai_settings(self):
        self.app_config["mic_device_name"] = self.mic_var.get()
        self.app_config["spk_device_name"] = self.spk_var.get()

        mic_text = self.mic_var.get()
        if mic_text.startswith("["):
            try:
                self.app_config["mic_device_index"] = int(mic_text.split("]")[0].replace("[", ""))
            except ValueError:
                pass

        spk_text = self.spk_var.get()
        if spk_text.startswith("["):
            try:
                self.app_config["spk_device_index"] = int(spk_text.split("]")[0].replace("[", ""))
            except ValueError:
                pass

        save_json(APP_CONFIG_PATH, self.app_config)

        self.user_memory["preferences"] = {k: v.get() for k, v in self.pref_vars.items()}
        self._save_user_memory()

        self.append_log(f"AI 설정 저장됨 — 마이크: {self.mic_var.get()}")
        messagebox.showinfo("저장 완료", "AI 설정이 저장되었습니다.")

    # ──────────────────────────────────────────────
    # 탭 8: 구매 이력 (재구매 + 삭제)
    # ──────────────────────────────────────────────
    def _build_history(self, parent):
        ctk.CTkLabel(
            parent, text="구매 이력",
            font=FONT_BOLD, text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        btn_bar = ctk.CTkFrame(parent, fg_color="transparent")
        btn_bar.pack(fill="x", padx=15, pady=(0, 5))

        ctk.CTkButton(
            btn_bar, text="새로고침", width=100, font=FONT_DEFAULT,
            fg_color=COLORS["accent_blue"],
            command=self._refresh_history,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_bar, text="선택 일괄 재구매", width=150, font=FONT_BOLD,
            fg_color=COLORS["accent"],
            command=self._batch_repurchase,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_bar, text="선택 삭제", width=100, font=FONT_BOLD,
            fg_color=COLORS["danger"],
            command=self._delete_selected_history,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_bar, text="전체 삭제", width=100, font=FONT_DEFAULT,
            fg_color="#8b0000",
            command=self._delete_all_history,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkLabel(btn_bar, text="수량:", font=FONT_DEFAULT).pack(side="left", padx=(15, 2))
        self.repurchase_qty = ctk.CTkEntry(btn_bar, width=60, placeholder_text="1")
        self.repurchase_qty.pack(side="left", padx=2)

        self.selected_label = ctk.CTkLabel(
            btn_bar, text="선택: 0건",
            font=FONT_DEFAULT, text_color=COLORS["text_secondary"],
        )
        self.selected_label.pack(side="right")

        style = ttk.Style()
        style.theme_use("default")
        style.configure(
            "Dark.Treeview",
            background="#16213e",
            foreground="#ffffff",
            fieldbackground="#16213e",
            font=(FONT_FAMILY, FONT_SMALL),
            rowheight=32,
        )
        style.configure(
            "Dark.Treeview.Heading",
            background="#0f3460",
            foreground="#ffffff",
            font=(FONT_FAMILY, FONT_SMALL, "bold"),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", "#e94560")],
            foreground=[("selected", "#ffffff")],
        )

        columns = ("id", "date", "site", "account", "product", "qty", "unit", "total")
        tree_frame = ctk.CTkFrame(parent, fg_color="transparent")
        tree_frame.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        self.history_tree = ttk.Treeview(
            tree_frame, columns=columns, show="headings",
            style="Dark.Treeview", selectmode="extended",
        )
        self.history_tree.heading("id", text="ID")
        self.history_tree.heading("date", text="날짜")
        self.history_tree.heading("site", text="사이트")
        self.history_tree.heading("account", text="계정")
        self.history_tree.heading("product", text="상품명")
        self.history_tree.heading("qty", text="수량")
        self.history_tree.heading("unit", text="단가")
        self.history_tree.heading("total", text="총액")

        self.history_tree.column("id", width=40, anchor="center")
        self.history_tree.column("date", width=130, anchor="center")
        self.history_tree.column("site", width=80, anchor="center")
        self.history_tree.column("account", width=100, anchor="w")
        self.history_tree.column("product", width=250, anchor="w")
        self.history_tree.column("qty", width=50, anchor="center")
        self.history_tree.column("unit", width=80, anchor="e")
        self.history_tree.column("total", width=90, anchor="e")

        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.history_tree.yview)
        self.history_tree.configure(yscrollcommand=scrollbar.set)
        self.history_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self._refresh_history()

    def _refresh_history(self):
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)
        if hasattr(self, "repurchase_set"):
            self.repurchase_set.clear()
        if hasattr(self, "_history_db_ids"):
            self._history_db_ids.clear()
        if hasattr(self, "selected_label"):
            self._update_selected_label()

        rows = get_purchase_history_from_db()
        for row in rows:
            self.history_tree.insert("", "end", values=(
                row.get("id", ""),
                (row.get("purchased_at") or row.get("created_at") or "")[:16],
                row.get("site", ""),
                row.get("account_alias") or row.get("account_id", "") or "-",
                (row.get("product") or row.get("product_name", ""))[:40],
                row.get("quantity", 1),
                f"{int(row.get('unit_price', 0)):,}",
                f"{int(row.get('total_price', 0) or row.get('krw_total_price', 0)):,}",
            ))

    def _update_selected_label(self):
        if hasattr(self, "selected_label"):
            sel = self.history_tree.selection()
            self.selected_label.configure(text=f"선택: {len(sel)}건")

    def _delete_selected_history(self):
        selected = self.history_tree.selection()
        if not selected:
            messagebox.showinfo("알림", "삭제할 항목을 선택하세요.")
            return

        count = len(selected)
        confirm = messagebox.askyesno(
            "삭제 확인",
            f"선택한 {count}건의 구매 이력을 삭제하시겠습니까?\n이 작업은 되돌릴 수 없습니다.",
        )
        if not confirm:
            return

        try:
            from purchase_backend.purchase_db import delete_purchase
            for item in selected:
                vals = self.history_tree.item(item, "values")
                if vals:
                    delete_purchase(int(vals[0]))
        except Exception as e:
            self.append_log(f"삭제 오류: {e}")
        self.append_log(f"구매 이력 {count}건 삭제됨")
        self._refresh_history()

    def _delete_all_history(self):
        confirm = messagebox.askyesno(
            "전체 삭제",
            "모든 구매 이력을 삭제하시겠습니까?\n이 작업은 되돌릴 수 없습니다.",
        )
        if not confirm:
            return

        try:
            from purchase_backend.purchase_db import delete_all_purchases
            delete_all_purchases()
            self.append_log("전체 구매 이력 삭제됨")
        except Exception as e:
            self.append_log(f"전체 삭제 오류: {e}")
        self._refresh_history()

    def _batch_repurchase(self):
        selected = self.history_tree.selection()
        if not selected:
            messagebox.showinfo("알림", "재구매할 상품을 선택하세요.")
            return

        qty_text = getattr(self, "repurchase_qty", None)
        qty_val = qty_text.get().strip() if qty_text else ""
        new_qty = int(qty_val) if qty_val.isdigit() else 0

        items = []
        for item in selected:
            vals = self.history_tree.item(item, "values")
            if vals:
                items.append({
                    "site": vals[2],
                    "account": vals[3],
                    "product_name": vals[4],
                    "quantity": new_qty if new_qty > 0 else (int(vals[5]) if str(vals[5]).replace(",", "").isdigit() else 1),
                    "unit_price": int(str(vals[6]).replace(",", "")) if str(vals[6]).replace(",", "").replace("-", "").isdigit() else 0,
                })

        summary = "\n".join([f"  • {it['product_name']} ({it['site']})" for it in items])
        confirm = messagebox.askyesno(
            "일괄 재구매 확인",
            f"다음 {len(items)}개 상품을 재구매하시겠습니까?\n\n{summary}\n\n"
            "확인을 누르면 AI 비서가 자동으로 구매를 시작합니다.",
        )
        if confirm:
            self._execute_batch_repurchase(items)

    def _execute_batch_repurchase(self, items):
        command = {
            "action": "batch_repurchase",
            "items": items,
            "requested_at": datetime.now().isoformat(),
        }
        save_json(str(BASE_DIR / "repurchase_queue.json"), command)
        self.append_log(f"일괄 재구매 요청: {len(items)}건 → repurchase_queue.json 저장됨")
        messagebox.showinfo(
            "재구매 요청 완료",
            f"{len(items)}건의 재구매 명령이 대기열에 추가되었습니다.\nAI 비서가 자동으로 처리합니다.",
        )
        self._refresh_history()

    def _build_site_memory_viewer(self, parent):
        ctk.CTkLabel(
            parent, text="사이트별 학습된 데이터 (site_memory.json)",
            font=FONT_BOLD, text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=15, pady=(10, 5))

        ctk.CTkLabel(
            parent,
            text="브라우저가 각 사이트에서 학습한 로그인 폼, 검색 필드, 결제 흐름 정보입니다.\n사이트를 선택하면 상세 데이터를 확인할 수 있습니다.",
            font=FONT_SMALL_NORMAL, text_color=COLORS["text_secondary"], justify="left",
        ).pack(anchor="w", padx=15, pady=(0, 10))

        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", padx=15, pady=(0, 5))

        ctk.CTkLabel(top, text="사이트 선택:", font=FONT_DEFAULT).pack(side="left", padx=(0, 5))
        self.sm_site_var = ctk.StringVar(value="")
        self.sm_combo = ctk.CTkComboBox(
            top, variable=self.sm_site_var, values=[""],
            width=250, font=FONT_DEFAULT,
            command=self._on_sm_site_selected,
        )
        self.sm_combo.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            top, text="새로고침", width=90, font=FONT_DEFAULT,
            fg_color=COLORS["accent_blue"],
            command=self._refresh_site_memory_list,
        ).pack(side="left", padx=(0, 5))

        ctk.CTkButton(
            top, text="선택 사이트 학습 삭제", width=160, font=FONT_DEFAULT,
            fg_color=COLORS["danger"],
            command=self._delete_site_memory,
        ).pack(side="left", padx=(0, 5))

        ctk.CTkButton(
            top, text="전체 초기화", width=100, font=FONT_DEFAULT,
            fg_color=COLORS["danger"],
            command=self._clear_all_site_memory,
        ).pack(side="right")

        self.sm_detail_text = ctk.CTkTextbox(
            parent, font=FONT_LOG, fg_color="#0d1117",
            text_color="#c9d1d9", corner_radius=8, wrap="word",
        )
        self.sm_detail_text.pack(fill="both", expand=True, padx=15, pady=(5, 10))

        self._refresh_site_memory_list()

    def _refresh_site_memory_list(self):
        self.site_memory = load_json(SITE_MEMORY_PATH, {})
        sites = list(self.site_memory.keys()) if self.site_memory else ["(학습 데이터 없음)"]
        self.sm_combo.configure(values=sites)
        if sites:
            self.sm_site_var.set(sites[0])
            self._on_sm_site_selected(sites[0])

    def _on_sm_site_selected(self, site_name):
        self.sm_detail_text.delete("0.0", "end")
        data = self.site_memory.get(site_name, {})
        if not data:
            self.sm_detail_text.insert("end", "이 사이트에 학습된 데이터가 없습니다.")
            return
        pretty = json.dumps(data, ensure_ascii=False, indent=2)
        self.sm_detail_text.insert("end", f"=== {site_name} ===\n\n{pretty}")

    def _delete_site_memory(self):
        site = self.sm_site_var.get()
        if site and site in self.site_memory:
            if messagebox.askyesno("삭제 확인", f"'{site}'의 학습 데이터를 삭제하시겠습니까?"):
                del self.site_memory[site]
                save_json(SITE_MEMORY_PATH, self.site_memory)
                self._refresh_site_memory_list()
                self.append_log(f"학습 데이터 삭제: {site}")

    def _clear_all_site_memory(self):
        if messagebox.askyesno("전체 초기화", "모든 사이트의 학습 데이터를 삭제하시겠습니까?\n이 작업은 되돌릴 수 없습니다."):
            self.site_memory = {}
            save_json(SITE_MEMORY_PATH, self.site_memory)
            self._refresh_site_memory_list()
            self.append_log("전체 학습 데이터 초기화됨")

    def _save_user_memory(self):
        save_json(USER_MEMORY_PATH, self.user_memory)
        try:
            self.append_log("설정 저장됨 → AI 비서에 실시간 반영됩니다")
        except Exception:
            pass


def launch_settings():
    app = SettingsApp()
    app.mainloop()


if __name__ == "__main__":
    launch_settings()
