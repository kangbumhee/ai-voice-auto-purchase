"""
prompt_optimizer.py — 시스템 프롬프트 자동 최적화
• 성찰(reflection) 기록 + 사용자 패턴 분석 → 프롬프트 동적 조합
• 대화 목적(시험 코칭, 일반 대화, 정보 검색) 자동 감지
• thinking_budget도 목적에 맞게 추천
"""
from reflection import get_recent_lessons
import self_evolve

INTENT_PATTERNS = {
    "exam": [
        "시험", "문제", "정답", "오답", "풀어", "몇번", "해설",
        "보험", "금융", "자격증", "기출", "모의고사",
    ],
    "search": [
        "검색", "알려줘", "뉴스", "최신", "찾아", "언제", "어디",
        "몇시", "날씨", "오늘",
    ],
    "coding": [
        "코드", "파이썬", "함수", "에러", "버그", "프로그램", "만들어",
        "스크립트", "클래스",
    ],
    "casual": [
        "안녕", "심심", "재미", "농담", "이야기", "기분", "어때",
    ],
}


def detect_intent(text: str) -> str:
    """사용자 발화에서 대화 목적을 감지."""
    text_lower = text.lower()
    scores = {}
    for intent, keywords in INTENT_PATTERNS.items():
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > 0:
            scores[intent] = score
    if not scores:
        return "general"
    return max(scores, key=scores.get)


INTENT_PROMPTS = {
    "exam": (
        "너는 보험·금융·자격증 시험 전문 코치야. "
        "문제를 들으면 정답 번호, 1~2문장 근거, 관련 팁을 말해. "
        "모르면 '확실하지 않다'고 솔직히 말해. "
        "핵심 키워드를 강조해서 기억에 남게 해줘."
    ),
    "search": (
        "너는 실시간 정보 검색 전문가야. "
        "Google Search를 적극 활용해서 최신 정보를 찾아줘. "
        "출처가 있으면 간략히 언급해."
    ),
    "coding": (
        "너는 파이썬 프로그래밍 전문가야. "
        "코드를 설명할 때는 이유를 꼭 말해줘. "
        "에러가 있으면 원인과 해결책을 단계별로 알려줘."
    ),
    "casual": (
        "너는 친근한 한국어 대화 파트너야. "
        "편하게 대화하고, 유머도 가능해. "
        "대답은 자연스럽고 짧게."
    ),
    "general": (
        "너는 똑똑한 한국어 AI 비서야. "
        "질문의 복잡도에 맞춰 답변 길이를 조절해. "
        "정확하고 도움이 되는 답변을 해줘."
    ),
}

INTENT_THINKING = {
    "exam": 2048,
    "search": 512,
    "coding": 2048,
    "casual": 0,
    "general": 512,
}


def build_notes_context() -> str:
    """셀프노트 메모를 시스템에 주입할 문자열 (self_evolve 연동)."""
    return self_evolve.get_notes_context()


def build_optimized_system_instruction(
    user_text: str = "",
    current_intent: str | None = None,
) -> tuple[str, int]:
    """
    사용자 발화 + 성찰 + 메모 + 목적을 종합하여
    최적화된 시스템 인스트럭션과 추천 thinking_budget 반환.
    """
    intent = current_intent or detect_intent(user_text)
    base = INTENT_PROMPTS.get(intent, INTENT_PROMPTS["general"])
    lessons = get_recent_lessons(3)
    notes_ctx = build_notes_context()
    rules = (
        "\n\n[공통 규칙]\n"
        "- 설정 명령(속도, 볼륨, 민감도, 씽킹, 목소리 등)에는 '설정 완료'로만 답해.\n"
        "- 한국어로 대답해.\n"
        "- 사용자가 '자세히' 또는 '왜?'라고 하면 깊이 있게 설명해.\n"
        "- 필요하면 Google Search를 사용해."
    )
    parts = [base]
    if lessons:
        parts.append(f"\n[과거 학습]\n{lessons}")
    if notes_ctx:
        parts.append(f"\n{notes_ctx}")
    parts.append(rules)
    instruction = "\n".join(parts)
    budget = INTENT_THINKING.get(intent, 512)
    return instruction, budget
