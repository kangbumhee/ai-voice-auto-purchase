"""
음성 명령 파싱: 속도, 볼륨, 민감도, 메모리, thinking 수동 조절.
"""
import re

from config import State, THINK_LEVELS, ts
import beep as beep_mod
import memory


def _has_any(text: str, words: list[str]) -> bool:
    return any(w in text for w in words)


def process(state: State, mem: dict, user_full: str, ai_full: str) -> bool:
    """턴 완료 후 호출. 설정 변경이 있었으면 True 반환."""
    changed: list[str] = []
    t = (user_full + " " + ai_full).strip().lower()

    # ── 메모리 초기화 ──
    if _has_any(t, ["기억 지워", "메모리 삭제", "기록 삭제", "대화 삭제", "기억 초기화"]):
        memory.clear(mem)
        changed.append("메모리 초기화")

    # ── thinking 수동 ──
    if _has_any(t, ["깊게 생각", "deep think", "심층", "깊이 생각"]):
        if state.think_level != "deep":
            state.think_level = "deep"
            state.session_restart.set()
            changed.append(f"thinking→deep({THINK_LEVELS['deep']})")
    elif _has_any(t, ["가볍게 답", "빠르게 답", "간단히 답", "짧게 답"]):
        if state.think_level != "off":
            state.think_level = "off"
            state.session_restart.set()
            changed.append(f"thinking→off(0)")

    # ── 속도 ──
    new_speed = None
    for num in ["0.5", "0.75", "1.25", "1.5", "1.75", "2.5", "3.0", "1.0", "2.0", "3", "2", "1"]:
        if num in t and _has_any(t, ["배속", "배 속"]):
            new_speed = max(0.5, min(3.0, float(num)))
            break
    if new_speed is None:
        if _has_any(t, ["빠르게", "빨리", "더 빠르", "faster"]) and _has_any(t, ["해", "줘", "하", "말", "답"]):
            new_speed = min(state.speed + 0.5, 3.0)
        elif _has_any(t, ["느리게", "천천히", "더 느리", "slower"]) and _has_any(t, ["해", "줘", "하", "말", "답"]):
            new_speed = max(state.speed - 0.5, 0.5)
        elif _has_any(t, ["속도 보통", "속도 기본", "속도 원래"]):
            new_speed = 1.0
    m = re.search(r"속도\s*변경[:\s]*(\d+\.?\d*)", t)
    if m:
        new_speed = max(0.5, min(3.0, float(m.group(1))))
    if new_speed is not None and abs(new_speed - state.speed) > 0.01:
        state.speed = new_speed
        state.speed_changed.set()
        changed.append(f"속도→{state.speed}x")

    # ── 볼륨 ──
    new_vol = None
    if _has_any(t, ["소리 키", "소리 올", "볼륨 올", "볼륨 키", "소리 크", "louder", "소리키", "볼륨키"]):
        new_vol = min(state.volume + 0.3, 3.0)
    elif _has_any(t, ["소리 줄", "소리 내", "볼륨 줄", "볼륨 내", "소리 작", "quieter",
                      "소리줄", "볼륨줄", "목소리 줄", "목소리 작"]):
        new_vol = max(state.volume - 0.3, 0.1)
    elif _has_any(t, ["소리 보통", "볼륨 보통", "볼륨 기본", "소리 기본"]):
        new_vol = 1.0
    elif _has_any(t, ["반 더 줄", "반으로 줄", "반만", "절반"]):
        new_vol = max(state.volume * 0.5, 0.1)
    m = re.search(r"설정\s*:\s*볼륨\s*(\d+\.?\d*)", t)
    if m:
        new_vol = max(0.1, min(3.0, float(m.group(1))))
    if new_vol is not None and abs(new_vol - state.volume) > 0.01:
        state.volume = new_vol
        changed.append(f"볼륨→{state.volume:.1f}")

    # ── 민감도 ──
    new_sens = None
    if _has_any(t, ["민감"]) and _has_any(t, ["높", "올", "더"]):
        new_sens = max(state.sensitivity * 0.5, 0.001)
    elif _has_any(t, ["민감"]) and _has_any(t, ["낮", "줄", "내"]):
        new_sens = min(state.sensitivity * 2.0, 0.05)
    elif _has_any(t, ["둔감"]):
        new_sens = min(state.sensitivity * 2.0, 0.05)
    elif _has_any(t, ["민감도 보통", "민감도 기본"]):
        new_sens = 0.004
    m = re.search(r"설정\s*:\s*민감도\s*(\d+\.?\d*)", t)
    if m:
        new_sens = max(0.001, min(0.05, float(m.group(1))))
    if new_sens is not None and abs(new_sens - state.sensitivity) > 0.0001:
        state.sensitivity = new_sens
        changed.append(f"민감도→{state.sensitivity:.4f}")

    if changed:
        beep_mod.trigger(state, "setting")
        print(f"  [{ts()}] ★ {', '.join(changed)} ★")
    return len(changed) > 0
