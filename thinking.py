"""
발화 복잡도 분석 → thinking 레벨 자동 조절.
"""
from config import State, THINK_LEVELS, ts
import beep as beep_mod


# 키워드 사전
_DEEP_WORDS = frozenset([
    "왜", "이유", "자세히", "설명해", "분석해", "비교해", "차이",
    "원리", "근거", "논리", "어떻게 다", "왜 그런", "정확히",
    "깊이", "detail", "explain", "why", "구체적",
])

_EXAM_WORDS = frozenset([
    "번", "정답", "문제", "보험", "약관", "보상", "손해", "계약",
    "법", "조항", "규정", "시험", "기출", "해설", "풀어", "답",
    "맞", "틀", "선지", "보기", "사례", "판례",
])

_SIMPLE_WORDS = frozenset([
    "안녕", "ㅎㅇ", "뭐해", "응", "어", "네", "좋아", "알겠어",
    "고마워", "ㅋㅋ", "ㅎㅎ", "오케이", "ok", "hi", "hey",
])

_SETTING_WORDS = frozenset([
    "배속", "소리", "볼륨", "민감", "설정", "기억 지워", "메모리",
])


def _has_any(text: str, words: frozenset) -> bool:
    return any(w in text for w in words)


def analyze(text: str) -> str | None:
    """발화를 분석해 적절한 thinking 레벨 반환. 변경 불필요 시 None."""
    t = text.strip().lower()
    if not t or len(t) < 3:
        return None
    if _has_any(t, _SETTING_WORDS):
        return "off"
    if _has_any(t, _DEEP_WORDS):
        return "deep"
    if _has_any(t, _EXAM_WORDS):
        return "medium"
    if _has_any(t, _SIMPLE_WORDS) and len(t) < 15:
        return "off"
    return "light"


def auto_adjust(state: State, user_text: str) -> bool:
    """사용자 발화 기반 thinking 레벨 자동 조절. 변경되면 True."""
    new_level = analyze(user_text)
    if new_level is None or new_level == state.think_level:
        return False

    old = state.think_level
    old_budget = THINK_LEVELS[old]
    new_budget = THINK_LEVELS[new_level]
    state.think_level = new_level
    print(f"  [{ts()}] [auto-think] {old}({old_budget}) → {new_level}({new_budget})")
    beep_mod.trigger(state, "think")

    if abs(new_budget - old_budget) >= 1024:
        state.session_restart.set()
        print(f"  [{ts()}] [auto-think] 차이 큼 → 세션 재연결 예정")
    return True
