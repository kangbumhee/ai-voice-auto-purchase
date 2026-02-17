"""
logger.py — 통합 디버그 로깅
• 카테고리별 색상 + 타임스탬프
• log_level에 따라 필터링
"""
from datetime import datetime

COLORS = {
    "mic": "\033[36m",
    "vad": "\033[33m",
    "spk": "\033[35m",
    "gemini": "\033[32m",
    "tool": "\033[34m",
    "analyzer": "\033[96m",
    "memory": "\033[90m",
    "thinking": "\033[93m",
    "plugin": "\033[95m",
    "session": "\033[92m",
    "reflect": "\033[91m",
    "beep": "\033[37m",
    "error": "\033[31m",
    "system": "\033[97m",
    "command": "\033[94m",
}
RESET = "\033[0m"
LEVELS = {"debug": 0, "info": 1, "warn": 2, "error": 3}
_current_level = "debug"


def set_level(level: str) -> None:
    global _current_level
    _current_level = level


def log(category: str, msg: str, level: str = "debug", **kwargs) -> None:
    if LEVELS.get(level, 0) < LEVELS.get(_current_level, 0):
        return
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    color = COLORS.get(category, "")
    extra = ""
    if kwargs:
        parts = [f"{k}={v}" for k, v in kwargs.items()]
        extra = " | " + " ".join(parts)
    lvl_tag = ""
    if level == "warn":
        lvl_tag = "⚠ "
    elif level == "error":
        lvl_tag = "✖ "
    print(f"  {color}[{ts}] [{category}] {lvl_tag}{msg}{extra}{RESET}")


def log_separator(title: str = "") -> None:
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    if title:
        print(f"\n  \033[97m[{ts}] {'═'*20} {title} {'═'*20}{RESET}")
    else:
        print(f"  \033[90m{'─'*60}{RESET}")


def log_stats(category: str, **kwargs) -> None:
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    color = COLORS.get(category, "")
    print(f"  {color}[{ts}] [{category}] 통계:{RESET}")
    for k, v in kwargs.items():
        print(f"  {color}  ├ {k}: {v}{RESET}")


def log_turn_summary(turn_num: int, **kwargs) -> None:
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    print(f"\n  \033[97m[{ts}] ==== 턴 #{turn_num} 요약 ===={RESET}")
    for k, v in kwargs.items():
        print(f"  \033[97m  | {k}: {v}{RESET}")
    print(f"  \033[97m  ================================{RESET}\n")
