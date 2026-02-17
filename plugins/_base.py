"""
플러그인 베이스 — AI가 생성하는 플러그인의 규격.
"""
# 모든 플러그인은 다음 함수를 가질 수 있음 (선택적):
#
# def info() -> dict:
#     return {"name": "...", "description": "...", "version": "1.0"}
#
# async def execute(state, memory, **kwargs) -> str:
#     """플러그인 실행. 결과 문자열 반환."""
#     ...
#
# def on_turn(state, memory, user_text, ai_text) -> None:
#     """매 턴 완료 시 호출 (선택적)."""
#     ...
