"""
speaker_id.py — 실시간 화자 식별 (Speaker Identification)

작동 방식:
  1. 등록: 각 사용자가 5초간 말하면 음성 임베딩(256차원) 추출/저장
  2. 인식: VAD가 말 끝을 감지하면 해당 구간 임베딩 추출
  3. 등록된 임베딩과 코사인 유사도 비교 → 가장 유사한 화자 반환
  4. 유사도가 threshold 미만이면 "unknown"

한계: 동시에 겹쳐 말하면 정확도 하락. 순차 발화 권장.
"""
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import numpy as np

from logger import log

SPEAKERS_FILE = "speakers.json"
SAMPLE_RATE = 16000
SIMILARITY_THRESHOLD = 0.75
MIN_REGISTER_SECONDS = 3.0

_encoder = None
_encoder_loaded = False


def _load_encoder():
    global _encoder, _encoder_loaded
    if _encoder_loaded:
        return _encoder
    try:
        log("speaker", "음성 인코더 로드중 (첫 실행 시 모델 다운로드)...", level="info")
        t0 = time.time()
        from resemblyzer import VoiceEncoder
        _encoder = VoiceEncoder(device="cpu")
        _encoder_loaded = True
        log("speaker", "음성 인코더 로드 완료", level="info", 소요=f"{time.time() - t0:.1f}초")
        return _encoder
    except ImportError:
        log("speaker", "resemblyzer 미설치: pip install resemblyzer", level="error")
        return None
    except Exception as e:
        log("speaker", f"인코더 로드 실패: {e}", level="error")
        return None


@dataclass
class SpeakerProfile:
    name: str
    embedding: list
    registered_at: str = ""
    sample_duration: float = 0.0
    total_turns: int = 0


@dataclass
class SpeakerManager:
    profiles: dict = field(default_factory=dict)
    _is_registering: bool = False
    _register_name: str = ""
    _register_buffer: bytes = b""
    _register_start: float = 0.0

    def __post_init__(self):
        self._load_profiles()

    def _load_profiles(self):
        if not os.path.exists(SPEAKERS_FILE):
            log("speaker", "저장된 화자 프로필 없음", level="debug")
            return
        try:
            with open(SPEAKERS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for name, info in data.items():
                self.profiles[name] = SpeakerProfile(
                    name=name,
                    embedding=info["embedding"],
                    registered_at=info.get("registered_at", ""),
                    sample_duration=info.get("sample_duration", 0),
                    total_turns=info.get("total_turns", 0),
                )
            log("speaker", f"화자 {len(self.profiles)}명 로드됨", level="info", 화자=", ".join(self.profiles.keys()))
        except Exception as e:
            log("speaker", f"프로필 로드 실패: {e}", level="error")

    def _save_profiles(self):
        data = {
            name: {
                "embedding": p.embedding,
                "registered_at": p.registered_at,
                "sample_duration": p.sample_duration,
                "total_turns": p.total_turns,
            }
            for name, p in self.profiles.items()
        }
        with open(SPEAKERS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        log("speaker", f"프로필 저장 ({len(data)}명)", level="debug")

    def start_registration(self, name: str) -> None:
        self._is_registering = True
        self._register_name = name
        self._register_buffer = b""
        self._register_start = time.time()
        log("speaker", f"등록 시작: '{name}' — 5초간 말해주세요", level="info")

    def feed_registration_audio(self, pcm_bytes: bytes) -> Optional[str]:
        if not self._is_registering:
            return None
        self._register_buffer += pcm_bytes
        duration = len(self._register_buffer) / (SAMPLE_RATE * 2)
        if duration >= MIN_REGISTER_SECONDS + 2:
            return self._complete_registration()
        return None

    def _complete_registration(self) -> str:
        self._is_registering = False
        name = self._register_name
        audio_data = self._register_buffer
        encoder = _load_encoder()
        if encoder is None:
            return "등록 실패: 음성 인코더를 로드할 수 없습니다"
        try:
            samples = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            from resemblyzer import preprocess_wav
            processed = preprocess_wav(samples, source_sr=SAMPLE_RATE)
            embedding = encoder.embed_utterance(processed)
            duration = len(audio_data) / (SAMPLE_RATE * 2)
            self.profiles[name] = SpeakerProfile(
                name=name,
                embedding=embedding.tolist(),
                registered_at=datetime.now().isoformat(),
                sample_duration=round(duration, 1),
                total_turns=0,
            )
            self._save_profiles()
            log("speaker", f"등록 완료: '{name}'", level="info", 길이=f"{duration:.1f}초")
            return f"화자 '{name}' 등록 완료 ({duration:.1f}초 샘플)"
        except Exception as e:
            log("speaker", f"등록 실패: {e}", level="error")
            return f"등록 실패: {e}"

    def identify(self, pcm_bytes: bytes) -> tuple[str, float]:
        if not self.profiles:
            return ("unknown", 0.0)
        encoder = _load_encoder()
        if encoder is None:
            return ("unknown", 0.0)
        try:
            duration = len(pcm_bytes) / (SAMPLE_RATE * 2)
            if duration < 0.5:
                return ("unknown", 0.0)
            samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            from resemblyzer import preprocess_wav
            processed = preprocess_wav(samples, source_sr=SAMPLE_RATE)
            query_embedding = encoder.embed_utterance(processed)
            best_name = "unknown"
            best_score = 0.0
            all_scores = {}
            for name, profile in self.profiles.items():
                ref_emb = np.array(profile.embedding)
                score = float(self._cosine_similarity(query_embedding, ref_emb))
                all_scores[name] = round(score, 3)
                if score > best_score:
                    best_score = score
                    best_name = name
            if best_score < SIMILARITY_THRESHOLD:
                log("speaker", "화자 불명", level="debug", 최고점=f"{best_score:.3f}", 점수=all_scores)
                return ("unknown", best_score)
            self.profiles[best_name].total_turns += 1
            log("speaker", f"화자 식별: {best_name}", level="info", 유사도=f"{best_score:.3f}", 전체점수=all_scores)
            return (best_name, best_score)
        except Exception as e:
            log("speaker", f"식별 실패: {e}", level="error")
            return ("unknown", 0.0)

    @staticmethod
    def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        dot = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    def remove_speaker(self, name: str) -> str:
        if name in self.profiles:
            del self.profiles[name]
            self._save_profiles()
            log("speaker", f"화자 삭제: '{name}'", level="info")
            return f"화자 '{name}' 삭제 완료"
        return f"화자 '{name}'을 찾을 수 없습니다"

    def list_speakers(self) -> list[dict]:
        return [
            {
                "name": p.name,
                "registered_at": p.registered_at,
                "sample_duration": p.sample_duration,
                "total_turns": p.total_turns,
            }
            for p in self.profiles.values()
        ]

    @property
    def is_registering(self) -> bool:
        return self._is_registering

    @property
    def speaker_count(self) -> int:
        return len(self.profiles)
