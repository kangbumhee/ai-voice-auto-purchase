# reflection.py — 자기성찰: N턴마다 교훈 기록
import json
import time

from config import C
from audio_stream import _log


def load_reflections() -> list:
    try:
        if C.reflections_path.exists():
            data = json.loads(
                C.reflections_path.read_text(encoding="utf-8")
            )
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


def save_reflections(reflections: list):
    try:
        data = reflections[-C.MAX_REFLECTIONS:]
        C.reflections_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as e:
        _log("REFL", f"저장 실패: {e}")


def add_reflection(reflections: list, lesson: str) -> list:
    reflections.append({
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "lesson": lesson,
    })
    if len(reflections) > C.MAX_REFLECTIONS:
        reflections = reflections[-C.MAX_REFLECTIONS:]
    save_reflections(reflections)
    _log("REFL", f"💡 교훈 기록: {lesson[:60]}")
    return reflections


def should_reflect(turn_count: int) -> bool:
    return (
        turn_count > 0
        and turn_count % C.REFLECT_EVERY_N_TURNS == 0
    )


def get_recent_lessons(reflections: list, n: int = 5) -> str:
    if not reflections:
        return ""
    recent = reflections[-n:]
    lines = [f"- {r['lesson']}" for r in recent]
    return "[자기성찰 교훈]\n" + "\n".join(lines)


def auto_reflect(
    turn_count: int, reflections: list, recent_turns: list
) -> list:
    """최근 대화를 분석해서 자동 교훈 생성"""
    if not should_reflect(turn_count):
        return reflections

    recent = recent_turns[-10:]
    if not recent:
        return reflections

    short_answers = sum(
        1 for t in recent if len(t.get("ai", "")) < 20
    )
    user_frustrated = any(
        word in t.get("user", "")
        for t in recent
        for word in ["틀렸", "아니", "꺼져", "빨리", "답답"]
    )
    misrecognized = any(
        any(c in t.get("user", "") for c in "abcdefghijklmnopqrstuvwxyz")
        for t in recent
    )

    if user_frustrated:
        reflections = add_reflection(
            reflections,
            "사용자가 답답해함 → 더 빠르고 정확하게 답변해야 함",
        )
    if short_answers > 7:
        reflections = add_reflection(
            reflections,
            "답변이 너무 짧음 → 필요시 설명 추가",
        )
    if misrecognized:
        reflections = add_reflection(
            reflections,
            "음성 인식 오류 있음 → 한국어 인식 주의",
        )

    if not (user_frustrated or short_answers > 7 or misrecognized):
        reflections = add_reflection(
            reflections,
            f"{turn_count}턴 완료. 대화 정상 진행 중.",
        )

    return reflections
