"""
speech_analyzer.py — 사용자 음성 패턴 실시간 분석
• 말 속도 (음절/초) 추정 → AI 응답 속도 자동 조절
• 음량 평균 → AI 볼륨 자동 조절
• 감정/에너지 레벨 추정
"""
import time
from dataclasses import dataclass, field
from typing import List

import numpy as np


@dataclass
class SpeechStats:
    """한 턴의 음성 분석 결과."""
    start_time: float = 0.0
    end_time: float = 0.0
    duration_sec: float = 0.0
    char_count: int = 0
    chars_per_sec: float = 0.0
    avg_volume: float = 0.0
    peak_volume: float = 0.0
    energy_level: str = "normal"
    recommended_speed: float = 1.0
    recommended_volume: float = 1.0


@dataclass
class SpeechAnalyzer:
    """
    사용자 음성을 실시간 분석하여 AI 응답 파라미터를 자동 조절.
    start_turn() → feed_chunk() / feed_transcript() → end_turn() → get_recommendation
    """
    _turn_active: bool = False
    _turn_start: float = 0.0
    _volumes: List[float] = field(default_factory=list)
    _transcript_parts: List[str] = field(default_factory=list)
    _history: List[SpeechStats] = field(default_factory=list)
    MAX_HISTORY: int = 20

    current_speed: float = 1.5
    current_volume: float = 1.0
    auto_speed: bool = True
    auto_volume: bool = True

    SPEED_MAP = [
        (0.0, 3.0, 0.8),
        (3.0, 4.5, 1.0),
        (4.5, 6.0, 1.2),
        (6.0, 7.5, 1.5),
        (7.5, 9.0, 1.8),
        (9.0, 99.0, 2.0),
    ]
    VOLUME_MAP = [
        (0.000, 0.005, 0.6),
        (0.005, 0.015, 0.8),
        (0.015, 0.040, 1.0),
        (0.040, 0.100, 1.2),
        (0.100, 1.000, 1.5),
    ]

    def start_turn(self) -> None:
        """사용자가 말하기 시작 (VAD 트리거)."""
        self._turn_active = True
        self._turn_start = time.time()
        self._volumes.clear()
        self._transcript_parts.clear()
        print(f"  [analyzer] ▶ 턴 분석 시작")

    def feed_chunk(self, pcm_bytes: bytes) -> None:
        """매 오디오 청크의 음량을 수집."""
        if not self._turn_active:
            return
        samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
        vol = np.abs(samples).mean() / 32768.0
        self._volumes.append(vol)

    def feed_transcript(self, text: str) -> None:
        """Gemini 트랜스크립트 수신 시 텍스트 수집."""
        if text and text.strip():
            self._transcript_parts.append(text.strip())
            short = text.strip()[:40]
            suffix = "..." if len(text.strip()) > 40 else ""
            print(f"  [analyzer] 텍스트 수신: '{short}{suffix}'")

    def end_turn(self) -> SpeechStats:
        """사용자 발화 종료. 전체 분석 수행."""
        if not self._turn_active:
            return SpeechStats()
        self._turn_active = False
        now = time.time()
        duration = now - self._turn_start
        full_text = " ".join(self._transcript_parts)
        char_count = len(full_text.replace(" ", "").replace(".", "").replace(",", ""))
        chars_per_sec = char_count / max(duration, 0.1)
        if self._volumes:
            vols = np.array(self._volumes)
            avg_vol = float(np.mean(vols))
            peak_vol = float(np.max(vols))
        else:
            avg_vol = 0.0
            peak_vol = 0.0
        if avg_vol < 0.005:
            energy = "low"
        elif avg_vol < 0.03:
            energy = "normal"
        elif avg_vol < 0.08:
            energy = "high"
        else:
            energy = "very_high"
        rec_speed = self._map_speed(chars_per_sec)
        rec_volume = self._map_volume(avg_vol)
        stats = SpeechStats(
            start_time=self._turn_start,
            end_time=now,
            duration_sec=round(duration, 2),
            char_count=char_count,
            chars_per_sec=round(chars_per_sec, 1),
            avg_volume=round(avg_vol, 4),
            peak_volume=round(peak_vol, 4),
            energy_level=energy,
            recommended_speed=rec_speed,
            recommended_volume=rec_volume,
        )
        self._history.append(stats)
        if len(self._history) > self.MAX_HISTORY:
            self._history.pop(0)
        old_speed = self.current_speed
        old_volume = self.current_volume
        if self.auto_speed:
            self.current_speed = round(old_speed * 0.3 + rec_speed * 0.7, 1)
            self.current_speed = max(0.5, min(2.5, self.current_speed))
        if self.auto_volume:
            self.current_volume = round(old_volume * 0.3 + rec_volume * 0.7, 1)
            self.current_volume = max(0.3, min(2.0, self.current_volume))
        speed_changed = abs(self.current_speed - old_speed) >= 0.1
        vol_changed = abs(self.current_volume - old_volume) >= 0.1
        print(f"  [analyzer] ═══════════════════════════════════════")
        print(f"  [analyzer] 발화 분석 결과:")
        print(f"  [analyzer]   길이: {stats.duration_sec}초 | 글자: {stats.char_count}자")
        print(f"  [analyzer]   말속도: {stats.chars_per_sec}자/초 | 에너지: {stats.energy_level}")
        print(f"  [analyzer]   음량: 평균={stats.avg_volume:.4f} 최대={stats.peak_volume:.4f}")
        print(f"  [analyzer]   추천 → 속도:{rec_speed}x 볼륨:{rec_volume}")
        if speed_changed:
            print(f"  [analyzer]   ★ 속도 변경: {old_speed}x → {self.current_speed}x")
        if vol_changed:
            print(f"  [analyzer]   ★ 볼륨 변경: {old_volume} → {self.current_volume}")
        if not speed_changed and not vol_changed:
            print(f"  [analyzer]   (변경 없음: 속도={self.current_speed}x 볼륨={self.current_volume})")
        print(f"  [analyzer] ═══════════════════════════════════════")
        return stats

    def _map_speed(self, chars_per_sec: float) -> float:
        for low, high, speed in self.SPEED_MAP:
            if low <= chars_per_sec < high:
                return speed
        return 1.5

    def _map_volume(self, avg_vol: float) -> float:
        for low, high, vol in self.VOLUME_MAP:
            if low <= avg_vol < high:
                return vol
        return 1.0

    def get_trend(self) -> dict:
        """최근 대화 트렌드 (로그용)."""
        if len(self._history) < 2:
            return {"trend": "데이터 부족"}
        recent_3 = self._history[-3:]
        avg_speed = np.mean([s.chars_per_sec for s in recent_3])
        avg_vol = np.mean([s.avg_volume for s in recent_3])
        return {
            "recent_avg_speed": round(float(avg_speed), 1),
            "recent_avg_volume": round(float(avg_vol), 4),
            "turns_analyzed": len(self._history),
            "current_ai_speed": self.current_speed,
            "current_ai_volume": self.current_volume,
        }

    def force_speed(self, speed: float) -> None:
        """수동 속도 설정 (음성 명령 시)."""
        self.current_speed = speed
        self.auto_speed = False
        print(f"  [analyzer] 수동 속도 설정: {speed}x (자동 조절 OFF)")

    def force_volume(self, volume: float) -> None:
        """수동 볼륨 설정."""
        self.current_volume = volume
        self.auto_volume = False
        print(f"  [analyzer] 수동 볼륨 설정: {volume} (자동 조절 OFF)")

    def enable_auto(self) -> None:
        """자동 조절 다시 활성화."""
        self.auto_speed = True
        self.auto_volume = True
        print(f"  [analyzer] 자동 속도/볼륨 조절 ON")
