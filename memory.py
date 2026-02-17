# memory.py — 대화 기록 저장/로드
import json
import time

from config import C
from audio_stream import _log

MAX_TURNS = 50


def load_memory() -> list:
    try:
        if C.memory_path.exists():
            data = json.loads(C.memory_path.read_text(encoding="utf-8"))
            turns = data if isinstance(data, list) else []
            _log("MEM", f"로드 {len(turns)}턴")
            return turns[-MAX_TURNS:]
    except Exception as e:
        _log("MEM", f"로드 실패: {e}")
    return []


def save_memory(turns: list):
    try:
        data = turns[-MAX_TURNS:]
        C.memory_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as e:
        _log("MEM", f"저장 실패: {e}")


def add_turn(turns: list, user_text: str, ai_text: str) -> list:
    turns.append({
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "user": user_text,
        "ai": ai_text,
    })
    if len(turns) > MAX_TURNS:
        turns = turns[-MAX_TURNS:]
    save_memory(turns)
    return turns


def build_context_summary(turns: list, max_chars: int = 1000) -> str:
    if not turns:
        return ""

    lines = []
    total = 0
    for t in reversed(turns):
        line = f"사용자: {t.get('user', '')}\nAI: {t.get('ai', '')}"
        if total + len(line) > max_chars:
            break
        lines.insert(0, line)
        total += len(line)

    if not lines:
        return ""

    return "[최근 대화 기록]\n" + "\n---\n".join(lines)
