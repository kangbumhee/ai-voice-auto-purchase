# beep.py — beep_config.json 기반 효과음 (다른 개발 모드 마지막 소리)
import json
import threading
from pathlib import Path

import numpy as np
import sounddevice as sd

try:
    from config import C
    _CONFIG_PATH = C.PROJECT_DIR / "beep_config.json"
except Exception:
    _CONFIG_PATH = Path(__file__).resolve().parent / "beep_config.json"

_BEEP_CONFIG = None


def _load_config():
    global _BEEP_CONFIG
    if _BEEP_CONFIG is not None:
        return _BEEP_CONFIG
    try:
        if _CONFIG_PATH.exists():
            _BEEP_CONFIG = json.loads(
                _CONFIG_PATH.read_text(encoding="utf-8")
            )
            return _BEEP_CONFIG
    except Exception:
        pass
    _BEEP_CONFIG = {}
    return _BEEP_CONFIG


def _play_tone(freq: float, duration: float, volume: float = 0.3):
    """단일 톤 비동기 재생"""

    def _do():
        try:
            sr = 24000
            n = max(1, int(sr * duration))
            t = np.linspace(0, duration, n, False)
            wave = np.sin(2 * np.pi * freq * t) * volume
            fade = min(int(sr * 0.01), n // 4)
            if len(wave) > fade * 2:
                wave[:fade] *= np.linspace(0, 1, fade)
                wave[-fade:] *= np.linspace(1, 0, fade)
            sd.play(
                wave.astype(np.float32), sr,
                device=sd.default.device[1] if isinstance(sd.default.device, (list, tuple)) else None,
            )
        except Exception:
            pass

    threading.Thread(target=_do, daemon=True).start()


def _play_preset(name: str):
    """beep_config.json의 프리셋 재생 (연속 톤을 이어서 한 번 재생)"""
    cfg = _load_config()
    preset = cfg.get(name)
    if not preset or "frequencies" not in preset:
        return

    freqs = preset["frequencies"]
    durations = preset.get("durations")
    if not durations:
        durations = [0.07] * len(freqs)
    elif len(durations) < len(freqs):
        durations = durations + [durations[-1]] * (len(freqs) - len(durations))
    volume = preset.get("volume", 0.3)
    sr = 24000

    def _do():
        try:
            chunks = []
            for f, d in zip(freqs, durations):
                n = max(1, int(sr * d))
                t = np.linspace(0, d, n, False)
                wave = np.sin(2 * np.pi * f * t) * volume
                fade = min(int(sr * 0.01), n // 4)
                if len(wave) > fade * 2:
                    wave[:fade] *= np.linspace(0, 1, fade)
                    wave[-fade:] *= np.linspace(1, 0, fade)
                chunks.append(wave)
            if not chunks:
                return
            full = np.concatenate(chunks).astype(np.float32)
            dev = sd.default.device[1] if isinstance(sd.default.device, (list, tuple)) else None
            sd.play(full, sr, device=dev)
        except Exception:
            pass

    threading.Thread(target=_do, daemon=True).start()


def beep_listen():
    """말 감지 시 — listen 프리셋"""
    if _load_config().get("listen"):
        _play_preset("listen")
    else:
        _play_tone(880, 0.08, 0.2)


def beep_done():
    """턴 완료 시 — done 프리셋 (1108→880)"""
    if _load_config().get("done"):
        _play_preset("done")
    else:
        _play_tone(660, 0.1, 0.15)


def beep_error():
    """오류 시 — error 프리셋"""
    if _load_config().get("error"):
        _play_preset("error")
    else:
        _play_tone(330, 0.2, 0.25)


def beep_start():
    """시작 시 — setting 프리셋"""
    if _load_config().get("setting"):
        _play_preset("setting")
    else:
        _play_tone(440, 0.05, 0.15)
        _play_tone(880, 0.05, 0.15)
