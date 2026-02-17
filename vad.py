"""
클라이언트 사이드 Voice Activity Detection.
스마트 에코 방지 (AI 재생 중에도 사용자 인터럽트 감지) + 마이크 무음 경고.
"""
import time
import numpy as np
from collections import deque
from typing import TYPE_CHECKING

import config as C
from config import (
    State, VAD_SILENCE_CHUNKS, VAD_PREFIX_CHUNKS, IDLE_SEND_EVERY,
    CHUNK_SIZE, SEND_SAMPLE_RATE, MIN_SPEECH_CHUNKS, ECHO_CONFIRM_CHUNKS, ts,
)
import beep as beep_mod
from logger import log
from auto_gain import AutoGainController

if TYPE_CHECKING:
    from speech_analyzer import SpeechAnalyzer
    from speaker_id import SpeakerManager


class VADProcessor:
    """마이크 콜백 내에서 사용하는 VAD 상태 머신."""

    def __init__(
        self,
        state: State,
        loop,
        analyzer: "SpeechAnalyzer | None" = None,
        speaker_mgr: "SpeakerManager | None" = None,
    ) -> None:
        self._state = state
        self._loop = loop
        self._analyzer = analyzer
        self._speaker_mgr = speaker_mgr
        self._speaking = False
        self._silence_count = 0
        self._idle_count = 0
        self._chunk_count = 0
        self._speech_chunk_count = 0
        self._prefix = deque(maxlen=VAD_PREFIX_CHUNKS)
        self._speech_buffer = b""

        # 마이크 무음 감시
        self._zero_streak = 0
        self._mic_warned = False
        self._mic_alive = False
        self._start_time = time.time()
        self.ZERO_WARN_CHUNKS = 150      # ~5초
        self.ZERO_CRITICAL_CHUNKS = 310  # ~10초

        # 인터럽트 감지 (AI 재생 중)
        self._interrupt_streak = 0
        self._echo_confirm = ECHO_CONFIRM_CHUNKS  # 5청크 연속일 때만 인터럽트 확정

        # 최근 말 끝 시각 (짧은 간격 발화 합치기용 로그)
        self._last_speech_end = 0.0
        self._gap_threshold = 2.0  # 2초 이내 재시작이면 "말 재개" 로그

        # AI 재생 후 에코 쿨다운
        self._ai_stop_time = 0.0
        self._echo_cooldown = 0.3  # AI 재생 끝난 후 0.3초간 에코 무시

        # 자동 게인 (AGC) — Gemini 전송용 증폭
        self.agc = AutoGainController()

    def process_chunk(self, indata: np.ndarray) -> None:
        """마이크 콜백에서 호출. AI 재생 중에는 ECHO_THRESHOLD 이상만 인터럽트로 인정."""
        s = self._state
        mono = indata[:, 0].copy()
        pcm = mono.astype(np.int16).tobytes()
        mono_f = mono.astype(np.float32) / 32768.0
        volume = float(np.abs(mono_f).mean())
        peak = float(np.max(np.abs(mono_f)))

        # AGC: Gemini 전송용 증폭 (VAD 판정은 원본 음량 사용)
        boosted_pcm = self.agc.process(pcm)

        # 화자 등록 중이면 오디오 수집
        if self._speaker_mgr and self._speaker_mgr.is_registering:
            result = self._speaker_mgr.feed_registration_audio(pcm)
            if result:
                log("speaker", result, level="info")

        # 말하는 중이면 발화 버퍼에 축적 (화자 식별용)
        if self._speaking:
            self._speech_buffer += pcm

        # 마이크 상태 감시 (항상)
        self._check_mic_health(volume, peak)

        # ─── AI 재생 중: 스마트 에코 방지 ───
        if C.AI_IS_SPEAKING:
            if volume >= C.ECHO_THRESHOLD:
                self._interrupt_streak += 1
                if self._interrupt_streak >= self._echo_confirm:
                    log("vad", "인터럽트 확정 (AI 재생 중 사용자 음성)",
                        level="info", 음량=f"{volume:.4f}", 연속=self._interrupt_streak)
                    C.AI_IS_SPEAKING = False
                    self._interrupt_streak = 0

                    if not self._speaking:
                        self._speaking = True
                        self._silence_count = 0
                        self._speech_chunk_count = 0
                        self._speech_buffer = b""
                        log("vad", "말 감지 (인터럽트)", level="info", 음량=f"{volume:.4f}", gain=f"{self.agc.current_gain:.1f}x")
                        if self._analyzer:
                            self._analyzer.start_turn()
                        self._loop.call_soon_threadsafe(beep_mod.trigger, s, "listen")
                        for old_pcm in self._prefix:
                            self._loop.call_soon_threadsafe(s.audio_in.put_nowait, self.agc.apply_current_gain(old_pcm))
                            s.vad_sent += 1
                        self._prefix.clear()

                    self._loop.call_soon_threadsafe(s.audio_in.put_nowait, boosted_pcm)
                    s.vad_sent += 1
                    self._speech_chunk_count += 1
                    if self._analyzer:
                        self._analyzer.feed_chunk(pcm)
                else:
                    if self._interrupt_streak == 1:
                        log("vad", "에코/인터럽트 판별중...", level="debug", 음량=f"{volume:.4f}")
                    s.vad_skipped += 1
            else:
                self._interrupt_streak = 0
                s.vad_skipped += 1
                if self._speaking:
                    self._speaking = False
                    self._silence_count = 0
                    self._speech_chunk_count = 0
                    self._prefix.clear()
                    if self._analyzer:
                        self._analyzer.end_turn()
                if self._chunk_count % 50 == 0:
                    log("vad", "AI 재생중 (에코 차단)", level="debug", 음량=f"{volume:.4f}", 에코임계=f"{C.ECHO_THRESHOLD}")
            return

        # ─── AI 재생 직후 에코 쿨다운 ───
        if self._ai_stop_time > 0 and (time.time() - self._ai_stop_time) < self._echo_cooldown:
            s.vad_skipped += 1
            return

        # ─── AI 재생 중 아님: 일반 VAD ───
        self._interrupt_streak = 0
        self._chunk_count += 1
        threshold = s.sensitivity

        if self._chunk_count % 156 == 0:
            total = s.vad_sent + s.vad_skipped
            pct = s.vad_skipped / total * 100 if total > 0 else 0
            label = "말하는중" if self._speaking else "대기"
            log("mic", f"상태={label}", level="debug", 음량=f"{volume:.4f}", 임계=f"{threshold:.4f}", 절약=f"{pct:.0f}%")

        if volume >= threshold:
            if not self._speaking:
                self._speaking = True
                self._silence_count = 0
                self._idle_count = 0
                self._speech_chunk_count = 0
                self._speech_buffer = b""
                gap = time.time() - self._last_speech_end
                if gap < self._gap_threshold and self._last_speech_end > 0:
                    log("vad", f"말 재개 (간격 {gap:.1f}초 < {self._gap_threshold}초)", level="info", 음량=f"{volume:.4f}", gain=f"{self.agc.current_gain:.1f}x")
                else:
                    log("vad", "말 감지", level="info", 음량=f"{volume:.4f}", 피크=f"{peak:.4f}", gain=f"{self.agc.current_gain:.1f}x")
                if self._analyzer:
                    self._analyzer.start_turn()
                self._loop.call_soon_threadsafe(beep_mod.trigger, s, "listen")
                for old_pcm in self._prefix:
                    self._loop.call_soon_threadsafe(s.audio_in.put_nowait, self.agc.apply_current_gain(old_pcm))
                    s.vad_sent += 1
                self._prefix.clear()
            else:
                self._silence_count = 0
            self._speech_chunk_count += 1
            if self._analyzer:
                self._analyzer.feed_chunk(pcm)
            self._loop.call_soon_threadsafe(s.audio_in.put_nowait, boosted_pcm)
            s.vad_sent += 1
        else:
            if self._speaking:
                self._silence_count += 1
                self._loop.call_soon_threadsafe(s.audio_in.put_nowait, boosted_pcm)
                s.vad_sent += 1
                if self._silence_count >= VAD_SILENCE_CHUNKS:
                    self._last_speech_end = time.time()
                    if self._speech_chunk_count < MIN_SPEECH_CHUNKS:
                        log("vad", f"발화 무시 (너무 짧음: {self._speech_chunk_count}청크 < {MIN_SPEECH_CHUNKS})", level="debug")
                    else:
                        dur_sec = (self._speech_chunk_count + self._silence_count) * (CHUNK_SIZE / SEND_SAMPLE_RATE)
                        log("vad", "말 끝", level="info", 발화청크=self._speech_chunk_count, 침묵청크=self._silence_count, 길이=f"{dur_sec:.1f}초", gain=f"{self.agc.current_gain:.1f}x")
                        # 화자 식별 (0.5초 이상 발화이고 등록된 화자가 있을 때)
                        if self._speaker_mgr and self._speaker_mgr.speaker_count > 0:
                            min_bytes = int(SEND_SAMPLE_RATE * 2 * 0.5)
                            if len(self._speech_buffer) >= min_bytes:
                                speaker_name, score = self._speaker_mgr.identify(self._speech_buffer)
                                s.last_speaker = speaker_name
                                s.last_speaker_score = score
                                log("speaker", f"화자: {speaker_name} ({score:.2f})", level="info")
                        if self._analyzer:
                            self._analyzer.end_turn()
                        self._loop.call_soon_threadsafe(beep_mod.trigger, s, "done")
                    self._speech_buffer = b""
                    self._speaking = False
                    self._silence_count = 0
                    self._speech_chunk_count = 0
                    self._prefix.clear()
            else:
                self._idle_count += 1
                self._prefix.append(pcm)
                if self._idle_count % IDLE_SEND_EVERY == 0:
                    self._loop.call_soon_threadsafe(s.audio_in.put_nowait, boosted_pcm)
                    s.vad_sent += 1
                else:
                    s.vad_skipped += 1

    def _check_mic_health(self, volume: float, peak: float) -> None:
        """마이크 무음 연속 시 단계별 경고, 복구 시 로그."""
        if volume < 0.0001 and peak < 0.0001:
            self._zero_streak += 1
            if self._zero_streak == 94 and not self._mic_warned:
                elapsed = time.time() - self._start_time
                log("mic", "마이크 무음 3초 — 마이크가 음소거 상태일 수 있습니다", level="warn", 경과=f"{elapsed:.0f}초")
            if self._zero_streak == self.ZERO_WARN_CHUNKS:
                self._mic_warned = True
                log("mic", "마이크 무음 5초 지속!", level="warn")
                log("mic", "  1. 헤드셋 마이크 붐이 내려져 있는지 확인", level="warn")
                log("mic", "  2. Windows 설정 → 사운드 → 입력 장치 확인", level="warn")
                log("mic", "  3. 트레이 아이콘에서 마이크 음소거 해제", level="warn")
            if self._zero_streak == self.ZERO_CRITICAL_CHUNKS:
                log("mic", "마이크 무음 10초! 마이크가 꺼져있을 가능성 높음", level="error")
                log("mic", "  → Corsair VOID PRO: 마이크 붐을 내려주세요", level="error")
                log("mic", "  → 또는 iCUE 앱에서 마이크 상태를 확인하세요", level="error")
            if self._zero_streak > 0 and self._zero_streak % 937 == 0:
                secs = self._zero_streak * 0.032
                log("mic", f"마이크 무음 {secs:.0f}초째 — 마이크를 확인하세요", level="error")
        else:
            if self._zero_streak >= self.ZERO_WARN_CHUNKS and self._mic_warned:
                secs = self._zero_streak * 0.032
                log("mic", f"마이크 복구! ({secs:.0f}초 무음 후 정상 감지)", level="info", 음량=f"{volume:.4f}")
                self._mic_warned = False
            if not self._mic_alive and volume > 0.001:
                self._mic_alive = True
                startup_delay = time.time() - self._start_time
                log("mic", "마이크 첫 입력 감지", level="info", 시작후=f"{startup_delay:.1f}초", 음량=f"{volume:.4f}")
            self._zero_streak = 0

    def notify_ai_stopped(self) -> None:
        """스피커 재생이 끝날 때 호출 — 에코 쿨다운 시작."""
        self._ai_stop_time = time.time()
        log("vad", f"AI 재생 종료 → 에코 쿨다운 {self._echo_cooldown}초", level="debug")

    def get_stats(self) -> dict:
        total = self._state.vad_sent + self._state.vad_skipped
        pct = (self._state.vad_skipped / total * 100) if total > 0 else 0
        return {
            "전송": self._state.vad_sent,
            "스킵": self._state.vad_skipped,
            "절약율": f"{pct:.0f}%",
            "마이크상태": "정상" if self._mic_alive and self._zero_streak < 94 else "무음",
            "마이크활성": self._mic_alive,
        }
