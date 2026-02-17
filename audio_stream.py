"""audio_stream.py — 적응형 마이크 + 스피커 (인터럽트 최적화)"""
import asyncio
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import sounddevice as sd

import config as C


def _get_mic_device_index():
    """settings_ui에서 저장한 마이크 장치 인덱스 읽기 (None이면 시스템 기본)"""
    try:
        config_path = getattr(C, "PROJECT_DIR", Path(__file__).resolve().parent) / "app_config.json"
        if getattr(config_path, "exists", lambda: os.path.exists(config_path))():
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            idx = config.get("mic_device_index")
            if idx is not None:
                return int(idx)
    except Exception:
        pass
    return None


def _get_spk_device_index():
    """settings_ui에서 저장한 스피커 장치 인덱스 읽기 (None이면 시스템 기본)"""
    try:
        config_path = getattr(C, "PROJECT_DIR", Path(__file__).resolve().parent) / "app_config.json"
        if getattr(config_path, "exists", lambda: os.path.exists(config_path))():
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            idx = config.get("spk_device_index")
            if idx is not None:
                return int(idx)
    except Exception:
        pass
    return None


def _ts():
    return datetime.now().strftime("%H:%M:%S")


class UserProfile:
    """사용자 음성 특성 자동 학습"""

    def __init__(self):
        self.speech_volumes = []
        self.avg_speech_vol = 0.03
        self.noise_floor = 0.001
        self.optimal_gain = 5.0
        self._noise_samples = []
        self._load()

    def _load(self):
        try:
            with open(C.USER_PROFILE_FILE, "r") as f:
                data = json.load(f)
                self.avg_speech_vol = data.get("avg_speech_vol", 0.03)
                self.noise_floor = data.get("noise_floor", 0.001)
                self.optimal_gain = data.get("optimal_gain", 5.0)
                print(
                    f"[{_ts()}] [PROF] 프로파일 로드: "
                    f"vol={self.avg_speech_vol:.4f} "
                    f"gain={self.optimal_gain:.1f}x"
                )
        except Exception:
            print(f"[{_ts()}] [PROF] 새 사용자 — 자동 프로파일링 시작")

    def save(self):
        try:
            with open(C.USER_PROFILE_FILE, "w") as f:
                json.dump(
                    {
                        "avg_speech_vol": self.avg_speech_vol,
                        "noise_floor": self.noise_floor,
                        "optimal_gain": self.optimal_gain,
                    },
                    f,
                )
        except Exception:
            pass

    def update_noise(self, vol):
        self._noise_samples.append(vol)
        if len(self._noise_samples) > 100:
            self._noise_samples = self._noise_samples[-100:]
        self.noise_floor = float(np.percentile(self._noise_samples, 90))

    def update_speech(self, vol):
        self.speech_volumes.append(vol)
        if len(self.speech_volumes) > 200:
            self.speech_volumes = self.speech_volumes[-200:]
        self.avg_speech_vol = float(np.mean(self.speech_volumes))
        if self.avg_speech_vol > 0.001:
            self.optimal_gain = min(
                C.MIC_TARGET_VOLUME / self.avg_speech_vol, C.MIC_MAX_GAIN
            )

    def is_speech(self, vol) -> bool:
        return vol > self.noise_floor * 3 + 0.005


class InterruptManager:
    """스피커 재생 중 사용자 음성 감지 시 즉시 재생 중단"""

    def __init__(self):
        self.volume_threshold = getattr(C, "INTERRUPT_VOLUME", 0.03)
        self.speech_frames_needed = 3
        self.consecutive_speech = 0
        self.max_play_seconds = 10
        self._echo_ratio = 2.0

    def check_interrupt(self, mic_level: float, spk_level: float, is_playing: bool, play_start_time: float) -> bool:
        if not is_playing:
            return False
        elapsed = time.time() - play_start_time if play_start_time else 0
        if elapsed > self.max_play_seconds:
            return True
        if spk_level > 0.005 and mic_level < spk_level * self._echo_ratio:
            self.consecutive_speech = 0
            return False
        if mic_level >= self.volume_threshold:
            self.consecutive_speech += 1
        else:
            self.consecutive_speech = 0
        if self.consecutive_speech >= self.speech_frames_needed:
            self.consecutive_speech = 0
            return True
        return False


class AudioPlayer:
    def __init__(self):
        self._buffer = bytearray()
        self._lock = threading.Lock()
        self.is_playing = False
        self._play_start = None
        self._stream = None
        self._recent_output_vol = 0.0
        self._vol_lock = threading.Lock()

    @property
    def play_start_time(self) -> float:
        return self._play_start or 0

    def start(self, loop=None):
        spk_device = _get_spk_device_index()
        self._stream = sd.OutputStream(
            samplerate=C.RECV_RATE,
            channels=C.CHANNELS,
            dtype="int16",
            blocksize=1200,
            callback=self._cb,
            device=spk_device,
        )
        self._stream.start()
        print(f"[{_ts()}] [SPK ] 시작 rate={C.RECV_RATE} device={spk_device}")

    def stop(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        print(f"[{_ts()}] [SPK ] 정지")

    def enqueue(self, data: bytes):
        with self._lock:
            self._buffer.extend(data)
            # 버퍼 제한 없음 — clear()로만 제거

    def clear(self):
        with self._lock:
            self._buffer.clear()
            self.is_playing = False
            self._play_start = None
        print(f"[{_ts()}] [SPK🔇] 인터럽트 — 재생 중단")

    def buffer_ms(self) -> int:
        with self._lock:
            return int(len(self._buffer) / (C.RECV_RATE * 2) * 1000)

    def get_output_volume(self) -> float:
        with self._vol_lock:
            return self._recent_output_vol

    def _cb(self, outdata, frames, time_info, status):
        if status:
            print(f"[{_ts()}] [SPK⚠] {status}")
        need = frames * 2
        with self._lock:
            if len(self._buffer) >= need:
                data = bytes(self._buffer[:need])
                del self._buffer[:need]
                samples = np.frombuffer(data, dtype=np.int16)
                outdata[:, 0] = samples
                if not self.is_playing:
                    self.is_playing = True
                    self._play_start = time.time()
                vol = float(
                    np.abs(samples.astype(np.float32) / 32768.0).mean()
                )
                with self._vol_lock:
                    self._recent_output_vol = vol
            else:
                outdata.fill(0)
                with self._vol_lock:
                    self._recent_output_vol = 0.0
                if self.is_playing:
                    self.is_playing = False
                    if self._play_start is not None:
                        dur = time.time() - self._play_start
                        print(f"[{_ts()}] [SPK ] 재생 완료 ({dur:.1f}초)")
                        self._play_start = None


class AudioStreamer:
    def __init__(self):
        self._queue = None
        self._loop = None
        self._stream = None
        self._current_gain = 1.0
        self._last_mic_log = 0.0
        self._player = None
        self.profile = UserProfile()
        self._consecutive_silence = 0
        self._save_counter = 0
        self._interrupt_mgr = InterruptManager()

    def set_player(self, player: AudioPlayer):
        self._player = player

    def start(self, loop):
        self._queue = asyncio.Queue(maxsize=0)  # 무제한 — 키보드 팝업 대기 중 QueueFull 방지
        self._loop = loop
        self._current_gain = self.profile.optimal_gain
        mic_device = _get_mic_device_index()
        self._stream = sd.InputStream(
            samplerate=C.SEND_RATE,
            channels=C.CHANNELS,
            dtype="int16",
            blocksize=C.CHUNK_SAMPLES,
            callback=self._cb,
            device=mic_device,
        )
        self._stream.start()
        print(
            f"[{_ts()}] [MIC ] 시작 rate={C.SEND_RATE} chunk={C.CHUNK_MS}ms "
            f"gain={self._current_gain:.1f}x device={mic_device}"
        )

    def stop(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self.profile.save()
        print(
            f"[{_ts()}] [PROF] 저장: vol={self.profile.avg_speech_vol:.4f} "
            f"gain={self.profile.optimal_gain:.1f}x"
        )
        print(f"[{_ts()}] [MIC ] 정지")

    async def read_chunk(self) -> bytes:
        return await self._queue.get()

    def _cb(self, indata, frames, time_info, status):
        if status:
            print(f"[{_ts()}] [MIC⚠] {status}")

        audio_bytes = bytes(indata)
        samples = (
            np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
            / 32768.0
        )
        raw_vol = float(np.abs(samples).mean())
        boosted = np.clip(samples * self._current_gain, -1.0, 1.0)
        boosted_vol = float(np.abs(boosted).mean())

        # === 인터럽트 및 에코 판정 (개선) ===
        if self._player:
            spk_vol = self._player.get_output_volume()
            play_start = self._player.play_start_time

            # 인터럽트 체크 — boosted_vol 사용 (증폭 후 음성이 임계값 초과 시)
            if self._interrupt_mgr.check_interrupt(
                boosted_vol, spk_vol, self._player.is_playing, play_start
            ):
                self._player.clear()
                print(
                    f"[{_ts()}] [MIC ] 🛑 인터럽트 — mic={raw_vol:.4f} spk={spk_vol:.4f} "
                    "재생 중단"
                )

            # 에코: spk 재생 중이고 mic이 spk의 2배 미만이면 에코로 간주 → 무음 전송
            if self._player.is_playing and spk_vol > 0.005:
                if boosted_vol < spk_vol * 2.0:
                    silence = np.zeros(len(samples), dtype=np.int16).tobytes()
                    if self._loop and self._queue:
                        try:
                            self._loop.call_soon_threadsafe(
                                self._queue.put_nowait, silence
                            )
                        except asyncio.QueueFull:
                            pass
                        except Exception:
                            pass
                    now = time.time()
                    if now - self._last_mic_log >= 3.0:
                        print(
                            f"[{_ts()}] [MIC ] 🔕 에코 mic={raw_vol:.4f} "
                            f"spk={spk_vol:.4f}"
                        )
                        self._last_mic_log = now
                    return

        # === 프로파일 업데이트 ===
        is_speech = self.profile.is_speech(raw_vol)
        if is_speech:
            self.profile.update_speech(raw_vol)
            self._consecutive_silence = 0
        else:
            self._consecutive_silence += 1
            if not (self._player and self._player.is_playing):
                self.profile.update_noise(raw_vol)

        # === 적응형 증폭 (최소 게인 보장) ===
        target_gain = max(self.profile.optimal_gain, C.MIC_MIN_GAIN)
        self._current_gain = self._current_gain * 0.8 + target_gain * 0.2
        boosted = np.clip(samples * self._current_gain, -1.0, 1.0)
        amplified_bytes = (boosted * 32767).astype(np.int16).tobytes()

        # === 프로파일 저장 ===
        self._save_counter += 1
        if self._save_counter >= 500:
            self.profile.save()
            self._save_counter = 0

        # === 로그 ===
        now = time.time()
        interval = 1.0 if is_speech else 3.0
        if now - self._last_mic_log >= interval:
            tag = "🗣️" if is_speech else "🔇"
            print(
                f"[{_ts()}] [MIC ] {tag} raw={raw_vol:.4f} "
                f"boost={boosted_vol:.4f} gain={self._current_gain:.1f}x"
            )
            self._last_mic_log = now

        if self._loop and self._queue:
            try:
                self._loop.call_soon_threadsafe(
                    self._queue.put_nowait, amplified_bytes
                )
            except asyncio.QueueFull:
                pass
            except Exception:
                pass
