"""config.py — 핵심 설정 (최소화)"""
from pathlib import Path
import threading

# ── 모델 ──
MODEL = "gemini-2.5-flash-native-audio-preview-12-2025"
VOICE = "Kore"

# ── 오디오 ──
SEND_RATE = 16000  # 마이크 → Gemini (16 kHz)
RECV_RATE = 24000  # Gemini → 스피커 (24 kHz)
CHUNK_MS = 40
CHANNELS = 1
CHUNK_SAMPLES = int(SEND_RATE * CHUNK_MS / 1000)  # 640

# ── 마이크 증폭 ──
MIC_TARGET_VOLUME = 0.15
MIC_MAX_GAIN = 10.0
MIC_MIN_GAIN = 3.0  # 최소 게인 — 이 이하로 내려가지 않음
MIC_ZERO_WARN_SECONDS = 10.0
# 마이크 로그 간격: 음성 시 0.5초, 무음 시 2초
MIC_LOG_INTERVAL_SPEECH = 0.5
MIC_LOG_INTERVAL = 2.0

# ── 서버 VAD ──
SILENCE_DURATION_MS = 400
START_SENSITIVITY = "HIGH"
END_SENSITIVITY = "LOW"
PREFIX_PADDING_MS = 40

# ── 에코 제거 ──
ECHO_THRESHOLD_MULTIPLIER = 1.8
ECHO_BASE_OFFSET = 0.03

# ── 응답 ──
THINKING_BUDGET = 1  # 0이면 Turn 1에서 오디오 없이 끝나는 경우 있음
SPEED = 1.0

# ── 인터럽트 (클라이언트 감지용) ──
INTERRUPT_VOLUME = 0.03  # 이 볼륨 이상이면 사용자 발화로 간주 (0.06→0.03, 더 민감하게)

# ── 성찰 & 메모리 ──
REFLECT_EVERY_N_TURNS = 10
MAX_REFLECTIONS = 50
# 공격적 압축 — 턴 누적 시 지연 방지
CONTEXT_WINDOW_TRIGGER = 25_000
CONTEXT_WINDOW_TARGET = 16_000

# ── 경로 ──
PROJECT_DIR = Path(__file__).resolve().parent
USER_PROFILE_FILE = PROJECT_DIR / "user_profile.json"
MEMORY_FILE = PROJECT_DIR / "memory.json"
REFLECTION_FILE = PROJECT_DIR / "reflections.json"
SKILLS_FILE = PROJECT_DIR / "skills.json"
SESSION_HANDLE = PROJECT_DIR / "session_handle.json"

# ── 런타임 플래그 ──
is_running = True
_lock = threading.Lock()
