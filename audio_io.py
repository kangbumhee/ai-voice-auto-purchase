"""
마이크 입력 스트림 + 스피커 출력 스트림.
클라이언트 VAD 없음 — 오디오를 연속 스트리밍하고 서버(Gemini) VAD에 맡김.
"""
import asyncio
import numpy as np
import sounddevice as sd

import config as C
from config import State, SEND_SAMPLE_RATE, CHUNK_SIZE, ts
from logger import log

# 마이크 무음 경고용 (선택)
MIC_MUTE_WARN_CHUNKS = 50  # 연속 50청크(~1.6초) 무음 시 로그


async def mic_stream(state: State, send_coro, analyzer=None, speaker_mgr=None) -> None:
    """
    마이크 → audio_in 큐 → send_coro(Gemini 전송).
    모든 오디오를 끊김 없이 전송. 서버가 VAD 처리.
    """
    dev = sd.query_devices(kind="input")
    mic_ch = int(dev["max_input_channels"])
    loop = asyncio.get_event_loop()

    mic_zero_streak = [0]  # mutable for callback
    mic_warned = [False]

    def callback(indata, frames, time_info, status):
        if status:
            import sys
            print(f"  [{ts()}] [mic-warn] {status}", file=sys.stderr)
        mono = indata[:, 0].copy()
        pcm = mono.astype(np.int16).tobytes()

        # 화자 등록 중이면 복사본만 전달 (전송 경로와 분리)
        if speaker_mgr and speaker_mgr.is_registering:
            speaker_mgr.feed_registration_audio(pcm)

        # 마이크 무음 감지 (로깅만)
        vol = float(np.abs(mono.astype(np.float32) / 32768.0).mean())
        if vol < 0.0001:
            mic_zero_streak[0] += 1
            if mic_zero_streak[0] >= MIC_MUTE_WARN_CHUNKS and not mic_warned[0]:
                mic_warned[0] = True
                log("mic", "마이크 무음 — 음소거 상태일 수 있음", level="warn")
        else:
            if mic_zero_streak[0] >= MIC_MUTE_WARN_CHUNKS and mic_warned[0]:
                log("mic", "마이크 복구", level="info")
            mic_zero_streak[0] = 0
            mic_warned[0] = False

        # 무조건 전송 — 서버 VAD가 발화 감지
        try:
            loop.call_soon_threadsafe(state.audio_in.put_nowait, pcm)
        except asyncio.QueueFull:
            pass

    stream = sd.InputStream(
        samplerate=SEND_SAMPLE_RATE,
        channels=mic_ch,
        dtype="int16",
        blocksize=CHUNK_SIZE,
        callback=callback,
    )
    stream.start()
    print(f"  [{ts()}] [mic] {mic_ch}ch | 청크:{CHUNK_SIZE} | 서버 VAD (연속 스트리밍)")

    try:
        await send_coro(state)
    except asyncio.CancelledError:
        pass
    finally:
        stream.stop()
        stream.close()


async def speaker_stream(state: State) -> None:
    """audio_out 큐 → 스피커 재생. 인터럽트 시 서버가 알려주면 receive_audio에서 큐 비움 + AI_IS_SPEAKING=False."""
    while True:
        rate = state.playback_rate
        stream = sd.OutputStream(
            samplerate=rate, channels=1, dtype="int16", blocksize=CHUNK_SIZE
        )
        stream.start()
        print(f"  [{ts()}] [spk] {rate}Hz ({state.speed}x) 볼륨:{state.volume:.1f}")
        state.speed_changed.clear()

        try:
            while True:
                if state.speed_changed.is_set():
                    C.AI_IS_SPEAKING = False
                    stream.stop()
                    stream.close()
                    print(f"  [{ts()}] [spk] 속도 변경 → 재시작")
                    break
                try:
                    data = await asyncio.wait_for(state.audio_out.get(), timeout=0.1)
                    C.AI_IS_SPEAKING = True
                    arr = np.frombuffer(data, dtype=np.int16).astype(np.float32)
                    arr = arr * state.volume
                    arr = np.clip(arr, -32768, 32767).astype(np.int16)
                    await asyncio.to_thread(stream.write, arr.reshape(-1, 1))

                    # 서버가 interrupted 보내면 receive_audio가 AI_IS_SPEAKING=False + 큐 비움
                    if not C.AI_IS_SPEAKING:
                        dropped = 0
                        while not state.audio_out.empty():
                            try:
                                state.audio_out.get_nowait()
                                dropped += 1
                            except asyncio.QueueEmpty:
                                break
                        if dropped > 0:
                            log("spk", f"인터럽트 → 오디오 {dropped}청크 버림", level="info")
                        stream.stop()
                        stream.close()
                        break

                    if state.audio_out.empty():
                        await asyncio.sleep(0.1)
                        if state.audio_out.empty():
                            C.AI_IS_SPEAKING = False
                            log("spk", "재생 완료", level="debug")
                except asyncio.TimeoutError:
                    if state.audio_out.empty():
                        C.AI_IS_SPEAKING = False
                    continue
        except asyncio.CancelledError:
            C.AI_IS_SPEAKING = False
            stream.stop()
            stream.close()
            break
