"""
session_manager.py — 세션 재개(Session Resumption) + 컨텍스트 윈도우 압축
• 10분 연결 제한을 자동 극복 (세션 핸들 저장/복원)
• ContextWindowCompression으로 15분 세션 제한 해제 → 무제한 세션
"""
import json
import os

from google.genai import types

HANDLE_FILE = "session_handle.json"


def save_handle(handle: str) -> None:
    with open(HANDLE_FILE, "w", encoding="utf-8") as f:
        json.dump({"handle": handle}, f)


def load_handle() -> str | None:
    if not os.path.exists(HANDLE_FILE):
        return None
    try:
        with open(HANDLE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get("handle")
    except Exception:
        return None


def clear_handle() -> None:
    if os.path.exists(HANDLE_FILE):
        os.remove(HANDLE_FILE)


def get_session_resumption_config() -> types.SessionResumptionConfig:
    """이전 세션 핸들이 있으면 재개, 없으면 새 세션."""
    handle = load_handle()
    if handle:
        print(f"  ★ 이전 세션 재개 시도 (handle: {handle[:20]}...)")
    return types.SessionResumptionConfig(handle=handle)


def get_compression_config(
    trigger_tokens: int = 100000,
    target_tokens: int = 80000,
) -> types.ContextWindowCompressionConfig:
    """
    긴 세션에서 토큰 제한 초과 방지.
    활성화하면 세션 시간 제한(15분)이 해제되어 무제한 대화 가능.
    """
    return types.ContextWindowCompressionConfig(
        trigger_tokens=trigger_tokens,
        sliding_window=types.SlidingWindow(target_tokens=target_tokens),
    )
