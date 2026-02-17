"""
auto_gain.py — 자동 게인 컨트롤 (AGC)

작동 방식:
  1. 매 청크마다 음량 측정
  2. 최근 N청크의 평균 음량 추적
  3. 목표 음량 범위(TARGET)보다 낮으면 → gain 올림 (증폭)
  4. 목표보다 높으면 → gain 내림 (원복)
  5. 증폭된 오디오를 Gemini에 전송

VAD 판정은 원본 음량, Gemini 전송은 증폭된 오디오.
"""
import time
from dataclasses import dataclass, field
from typing import List

import numpy as np

from logger import log


@dataclass
class AutoGainController:
    # 목표 음량 범위
    target_low: float = 0.02   # 이 이하면 증폭 시작
    target_high: float = 0.08  # 이 이상이면 gain 내림
    target_ideal: float = 0.04  # 이상적인 음량

    # gain 제한
    min_gain: float = 1.0
    max_gain: float = 10.0

    # 변화 속도
    attack_rate: float = 0.05   # gain 올리는 속도 (청크당)
    release_rate: float = 0.1   # gain 내리는 속도 (더 빠르게 복귀)

    # 분석 윈도우
    window_size: int = 30  # 최근 30청크(~1초)의 음량으로 판단

    # 현재 상태
    current_gain: float = 1.0
    _volumes: List[float] = field(default_factory=list)
    _active: bool = True
    _log_interval: int = 0
    _last_gain_change_log: float = 0.0
    _prev_gain_for_log: float = 1.0

    def process(self, pcm_bytes: bytes) -> bytes:
        """
        PCM 오디오를 받아서 필요시 증폭하여 반환. 내부 상태 갱신.
        """
        if not self._active:
            return pcm_bytes

        samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
        raw_volume = float(np.abs(samples).mean()) / 32768.0

        if raw_volume < 0.0001:
            return pcm_bytes

        self._volumes.append(raw_volume)
        if len(self._volumes) > self.window_size:
            self._volumes.pop(0)

        avg_volume = float(np.mean(self._volumes)) if self._volumes else raw_volume

        desired_gain = self.current_gain

        if avg_volume < self.target_low:
            if avg_volume > 0.001:
                desired_gain = self.target_ideal / avg_volume
            else:
                desired_gain = self.max_gain
            desired_gain = min(desired_gain, self.max_gain)
        elif avg_volume > self.target_high:
            desired_gain = self.target_ideal / avg_volume
            desired_gain = max(desired_gain, self.min_gain)
        else:
            desired_gain = self.current_gain * 0.98 + 1.0 * 0.02

        if desired_gain > self.current_gain:
            self.current_gain += (desired_gain - self.current_gain) * self.attack_rate
        else:
            self.current_gain += (desired_gain - self.current_gain) * self.release_rate

        self.current_gain = max(self.min_gain, min(self.max_gain, self.current_gain))

        if abs(self.current_gain - self._prev_gain_for_log) > 0.5:
            self.on_gain_change(self._prev_gain_for_log, self.current_gain)
            self._prev_gain_for_log = self.current_gain

        if self.current_gain > 1.05:
            amplified = samples * self.current_gain
            amplified = np.clip(amplified, -32767, 32767)
            result = amplified.astype(np.int16).tobytes()
            boosted_volume = float(np.abs(amplified).mean()) / 32768.0

            self._log_interval += 1
            now = time.time()
            if self._log_interval % 50 == 0 or (now - self._last_gain_change_log > 3.0):
                self._last_gain_change_log = now
                log("agc", "증폭 적용중", level="debug",
                    원본=f"{raw_volume:.4f}",
                    증폭후=f"{boosted_volume:.4f}",
                    gain=f"{self.current_gain:.1f}x",
                    평균=f"{avg_volume:.4f}")
            return result
        return pcm_bytes

    def apply_current_gain(self, pcm_bytes: bytes) -> bytes:
        """현재 gain만 적용, 상태 갱신 없음 (prefix 재생 등에 사용)."""
        if not self._active or self.current_gain <= 1.05:
            return pcm_bytes
        samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
        amplified = np.clip(samples * self.current_gain, -32767, 32767)
        return amplified.astype(np.int16).tobytes()

    def get_effective_threshold(self, base_threshold: float) -> float:
        """VAD는 원본 음량 기준이므로 그대로 반환."""
        return base_threshold

    def on_gain_change(self, old_gain: float, new_gain: float) -> None:
        if new_gain > old_gain:
            log("agc", f"증폭 강화: {old_gain:.1f}x → {new_gain:.1f}x (목소리 작아짐 감지)", level="info")
        else:
            log("agc", f"증폭 완화: {old_gain:.1f}x → {new_gain:.1f}x (목소리 커짐 감지)", level="info")

    def get_status(self) -> dict:
        avg = float(np.mean(self._volumes)) if self._volumes else 0.0
        return {
            "gain": round(self.current_gain, 1),
            "avg_volume": round(avg, 4),
            "active": self._active,
            "boosting": self.current_gain > 1.05,
        }

    def enable(self) -> None:
        self._active = True
        log("agc", "자동 게인 ON", level="info")

    def disable(self) -> None:
        self._active = False
        self.current_gain = 1.0
        log("agc", "자동 게인 OFF (gain=1.0)", level="info")
