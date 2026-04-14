"""오디오 처리 유틸리티: VAD, PCM↔WAV 변환, 리샘플링"""

import io
import wave
import threading
import asyncio
from typing import Callable, Coroutine

import numpy as np
import discord

# Discord 오디오 포맷
DISCORD_SAMPLE_RATE = 48000
DISCORD_CHANNELS = 2
DISCORD_SAMPLE_WIDTH = 2  # 16-bit

# NIM API 오디오 포맷
NIM_SAMPLE_RATE = 16000
NIM_CHANNELS = 1
NIM_SAMPLE_WIDTH = 2  # 16-bit

# VAD 설정
SPEECH_THRESHOLD = 500        # RMS 에너지 임계값 (높일수록 민감도 감소)
SILENCE_FRAMES_THRESHOLD = 15  # 무음 15프레임(300ms) 후 발화 종료
MAX_SPEECH_FRAMES = 500        # 최대 발화 길이 10초 (500 × 20ms)
MIN_SPEECH_FRAMES = 5          # 최소 발화 길이 100ms (노이즈 필터)


class AudioProcessor:
    """오디오 포맷 변환 유틸리티 (정적 메서드 모음)"""

    @staticmethod
    def stereo_to_mono(pcm: bytes) -> bytes:
        """스테레오 PCM → 모노 PCM (좌우 채널 평균)"""
        samples = np.frombuffer(pcm, dtype=np.int16)
        left = samples[0::2].astype(np.int32)
        right = samples[1::2].astype(np.int32)
        mono = ((left + right) // 2).astype(np.int16)
        return mono.tobytes()

    @staticmethod
    def mono_to_stereo(pcm: bytes) -> bytes:
        """모노 PCM → 스테레오 PCM (채널 복제)"""
        samples = np.frombuffer(pcm, dtype=np.int16)
        stereo = np.repeat(samples[:, np.newaxis], 2, axis=1).flatten()
        return stereo.tobytes()

    @staticmethod
    def resample(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
        """PCM 선형 보간 리샘플링"""
        if src_rate == dst_rate:
            return pcm
        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        src_len = len(samples)
        dst_len = int(src_len * dst_rate / src_rate)
        if dst_len == 0:
            return b""
        indices = np.linspace(0, src_len - 1, dst_len)
        resampled = np.interp(indices, np.arange(src_len), samples).astype(np.int16)
        return resampled.tobytes()

    @staticmethod
    def pcm_to_wav(
        pcm: bytes,
        sample_rate: int = NIM_SAMPLE_RATE,
        channels: int = NIM_CHANNELS,
    ) -> bytes:
        """PCM bytes → WAV bytes"""
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(NIM_SAMPLE_WIDTH)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm)
        return buf.getvalue()

    @staticmethod
    def wav_to_pcm(wav_bytes: bytes) -> tuple[bytes, int, int]:
        """WAV bytes → (PCM bytes, sample_rate, channels)"""
        buf = io.BytesIO(wav_bytes)
        with wave.open(buf, "rb") as wf:
            sample_rate = wf.getframerate()
            channels = wf.getnchannels()
            pcm = wf.readframes(wf.getnframes())
        return pcm, sample_rate, channels

    @staticmethod
    def discord_pcm_to_nim_wav(discord_pcm: bytes) -> bytes:
        """Discord PCM (48kHz, stereo) → NIM WAV (16kHz, mono)"""
        mono = AudioProcessor.stereo_to_mono(discord_pcm)
        resampled = AudioProcessor.resample(mono, DISCORD_SAMPLE_RATE, NIM_SAMPLE_RATE)
        return AudioProcessor.pcm_to_wav(resampled)

    @staticmethod
    def nim_wav_to_discord_pcm(wav_bytes: bytes) -> bytes:
        """NIM WAV 응답 → Discord PCM (48kHz, stereo)"""
        pcm, src_rate, channels = AudioProcessor.wav_to_pcm(wav_bytes)
        if channels == 2:
            pcm = AudioProcessor.stereo_to_mono(pcm)
        if src_rate != DISCORD_SAMPLE_RATE:
            pcm = AudioProcessor.resample(pcm, src_rate, DISCORD_SAMPLE_RATE)
        return AudioProcessor.mono_to_stereo(pcm)

    @staticmethod
    def calculate_rms(pcm: bytes) -> float:
        """PCM 프레임의 RMS 에너지 계산"""
        if not pcm:
            return 0.0
        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        return float(np.sqrt(np.mean(samples**2)))


class VoiceAudioSink(discord.sinks.Sink):
    """
    실시간 VAD(음성 감지) + 발화 분할 Sink.

    py-cord VoiceClient.start_recording()에 전달하면,
    write()가 호출될 때마다 오디오를 처리하고
    발화 종료 시점에 utterance_callback을 비동기로 호출한다.
    """

    def __init__(
        self,
        loop: asyncio.AbstractEventLoop,
        utterance_callback: Callable[[int, bytes], Coroutine],
    ) -> None:
        super().__init__()
        self._loop = loop
        self._utterance_callback = utterance_callback
        self._lock = threading.Lock()

        # 사용자 ID → 상태
        self._user_buffers: dict[int, list[bytes]] = {}
        self._user_silence_frames: dict[int, int] = {}
        self._user_speech_active: dict[int, bool] = {}
        self._user_total_frames: dict[int, int] = {}

    @discord.sinks.Filters.container
    def write(self, data: bytes, user: int) -> None:
        """
        py-cord에서 20ms마다 호출.
        data: 48kHz, 16-bit, stereo PCM (little-endian)
        user: 사용자 ID (int) — py-cord가 ssrc_map에서 추출한 정수값
        """
        user_id = user

        # Discord PCM → 16kHz mono (NIM 포맷)
        mono = AudioProcessor.stereo_to_mono(data)
        resampled = AudioProcessor.resample(mono, DISCORD_SAMPLE_RATE, NIM_SAMPLE_RATE)

        rms = AudioProcessor.calculate_rms(resampled)
        is_speech = rms > SPEECH_THRESHOLD

        with self._lock:
            if is_speech:
                self._user_speech_active[user_id] = True
                self._user_silence_frames[user_id] = 0
                self._user_buffers.setdefault(user_id, []).append(resampled)
                self._user_total_frames[user_id] = (
                    self._user_total_frames.get(user_id, 0) + 1
                )
                # 최대 길이 초과 → 강제 종료
                if self._user_total_frames[user_id] >= MAX_SPEECH_FRAMES:
                    self._flush_user(user_id)

            elif self._user_speech_active.get(user_id, False):
                # 발화 중이었던 사용자의 무음 구간도 버퍼에 포함 (자연스러운 끊김 처리)
                self._user_buffers.setdefault(user_id, []).append(resampled)
                self._user_silence_frames[user_id] = (
                    self._user_silence_frames.get(user_id, 0) + 1
                )
                self._user_total_frames[user_id] = (
                    self._user_total_frames.get(user_id, 0) + 1
                )
                # 무음 임계값 초과 → 발화 종료
                if self._user_silence_frames[user_id] >= SILENCE_FRAMES_THRESHOLD:
                    self._flush_user(user_id)

    def _flush_user(self, user_id: int) -> None:
        """발화 버퍼를 콜백으로 전달 (반드시 _lock 보유 상태에서 호출)"""
        frames = self._user_buffers.get(user_id, [])

        # 상태 초기화
        self._user_buffers[user_id] = []
        self._user_speech_active[user_id] = False
        self._user_silence_frames[user_id] = 0
        self._user_total_frames[user_id] = 0

        # 최소 길이 미만은 노이즈로 간주하고 무시
        if len(frames) < MIN_SPEECH_FRAMES:
            return

        audio_pcm = b"".join(frames)
        wav_bytes = AudioProcessor.pcm_to_wav(audio_pcm)

        # asyncio 루프에 콜백 스케줄 (스레드 안전)
        asyncio.run_coroutine_threadsafe(
            self._utterance_callback(user_id, wav_bytes),
            self._loop,
        )

    def cleanup(self) -> None:
        with self._lock:
            self._user_buffers.clear()
            self._user_speech_active.clear()
            self._user_silence_frames.clear()
            self._user_total_frames.clear()
