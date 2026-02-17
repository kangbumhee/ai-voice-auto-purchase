"""coach.py — 진입점"""
import sys
import os

# 출력 즉시 flush (settings_ui 로그 실시간 표시)
os.environ.setdefault("PYTHONUNBUFFERED", "1")
try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except Exception:
    pass

# 모든 print를 flush=True로 강제
_original_print = print
def print(*args, **kwargs):
    kwargs.setdefault("flush", True)
    _original_print(*args, **kwargs)

import asyncio
from datetime import datetime
from pathlib import Path

import config as C
from gemini_session import GeminiSession, log_bridge

# 대시보드 실시간 로그: subprocess PIPE로 전달
sys.stdout = log_bridge


def _ts():
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def _load_env():
    env_path = C.PROJECT_DIR / ".env"
    if not env_path.exists():
        return
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                value = line.split("=", 1)[1].strip().strip("'\"")
                os.environ["GEMINI_API_KEY"] = value
                break
    except Exception:
        pass


def main():
    _load_env()
    api_key = os.getenv("GEMINI_API_KEY", "")

    print(f"[{_ts()}] [BOOT] {'='*50}")
    print(f"[{_ts()}] [BOOT] 🎙️ AI 음성 코치")
    print(f"[{_ts()}] [BOOT] 모델: {C.MODEL}")
    print(f"[{_ts()}] [BOOT] 음성: {C.VOICE}")
    print(f"[{_ts()}] [BOOT] 청크: {C.CHUNK_MS}ms ({C.CHUNK_SAMPLES} 샘플)")
    print(
        f"[{_ts()}] [BOOT] VAD: silence={C.SILENCE_DURATION_MS}ms "
        f"start=HIGH end=LOW pad={C.PREFIX_PADDING_MS}ms"
    )
    print(
        f"[{_ts()}] [BOOT] 증폭: target={C.MIC_TARGET_VOLUME} "
        f"max={C.MIC_MAX_GAIN}x"
    )
    print(
        f"[{_ts()}] [BOOT] thinking={getattr(C, 'THINKING_BUDGET', 0)} "
        f"인터럽트볼륨={C.INTERRUPT_VOLUME}"
    )
    print(f"[{_ts()}] [BOOT] 성찰: 매 {C.REFLECT_EVERY_N_TURNS}턴")
    print(
        f"[{_ts()}] [BOOT] 압축: {C.CONTEXT_WINDOW_TRIGGER}→"
        f"{C.CONTEXT_WINDOW_TARGET} 토큰"
    )
    print(
        f"[{_ts()}] [BOOT] 오디오: {C.SEND_RATE}Hz → Gemini → {C.RECV_RATE}Hz"
    )
    print(f"[{_ts()}] [BOOT] {'='*50}")

    if not api_key:
        print(f"[{_ts()}] [ERR ] GEMINI_API_KEY 없음 — .env 파일 확인")
        sys.exit(1)

    print(f"[{_ts()}] [BOOT] API 키: ...{api_key[-8:]}")

    session = GeminiSession(api_key)

    try:
        asyncio.run(session.run())
    except KeyboardInterrupt:
        C.is_running = False
        print(f"\n[{_ts()}] [EXIT] 사용자 종료")


if __name__ == "__main__":
    main()
