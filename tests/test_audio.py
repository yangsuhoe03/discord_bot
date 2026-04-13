"""bot/utils/audio.py 단위 테스트"""

import io
import wave

import numpy as np
import pytest

from bot.utils.audio import AudioProcessor, DISCORD_SAMPLE_RATE, NIM_SAMPLE_RATE


def make_pcm(num_samples: int, channels: int = 1, value: int = 1000) -> bytes:
    """테스트용 고정값 PCM 생성"""
    samples = np.full(num_samples * channels, value, dtype=np.int16)
    return samples.tobytes()


def make_sine_pcm(num_samples: int, channels: int = 1, freq: int = 440) -> bytes:
    """테스트용 사인파 PCM 생성"""
    t = np.linspace(0, num_samples / NIM_SAMPLE_RATE, num_samples)
    wave_data = (np.sin(2 * np.pi * freq * t) * 10000).astype(np.int16)
    if channels == 2:
        wave_data = np.repeat(wave_data[:, np.newaxis], 2, axis=1).flatten()
    return wave_data.tobytes()


class TestStereoToMono:
    def test_length_halved(self):
        pcm = make_pcm(100, channels=2)
        mono = AudioProcessor.stereo_to_mono(pcm)
        assert len(mono) == len(pcm) // 2

    def test_identical_channels_preserved(self):
        """좌우 채널이 같으면 모노도 같은 값이어야 함"""
        value = 5000
        pcm = make_pcm(10, channels=2, value=value)
        mono = AudioProcessor.stereo_to_mono(pcm)
        samples = np.frombuffer(mono, dtype=np.int16)
        assert all(s == value for s in samples)

    def test_average_of_channels(self):
        """좌=1000, 우=3000 → 모노=2000"""
        samples = np.zeros(20, dtype=np.int16)
        samples[0::2] = 1000  # 좌
        samples[1::2] = 3000  # 우
        mono = AudioProcessor.stereo_to_mono(samples.tobytes())
        result = np.frombuffer(mono, dtype=np.int16)
        assert all(s == 2000 for s in result)


class TestMonoToStereo:
    def test_length_doubled(self):
        pcm = make_pcm(100, channels=1)
        stereo = AudioProcessor.mono_to_stereo(pcm)
        assert len(stereo) == len(pcm) * 2

    def test_channels_are_identical(self):
        """모노 → 스테레오: 좌=우여야 함"""
        pcm = make_pcm(10, channels=1, value=7777)
        stereo = AudioProcessor.mono_to_stereo(pcm)
        samples = np.frombuffer(stereo, dtype=np.int16)
        left = samples[0::2]
        right = samples[1::2]
        np.testing.assert_array_equal(left, right)


class TestResample:
    def test_same_rate_returns_same(self):
        pcm = make_pcm(100)
        result = AudioProcessor.resample(pcm, 16000, 16000)
        assert result == pcm

    def test_downsample_length(self):
        """48kHz → 16kHz: 길이가 1/3이 되어야 함"""
        pcm = make_pcm(480, channels=1)  # 10ms @ 48kHz
        result = AudioProcessor.resample(pcm, DISCORD_SAMPLE_RATE, NIM_SAMPLE_RATE)
        expected_samples = 480 * NIM_SAMPLE_RATE // DISCORD_SAMPLE_RATE
        actual_samples = len(result) // 2
        assert actual_samples == expected_samples

    def test_upsample_length(self):
        """16kHz → 48kHz: 길이가 3배가 되어야 함"""
        pcm = make_pcm(160, channels=1)  # 10ms @ 16kHz
        result = AudioProcessor.resample(pcm, NIM_SAMPLE_RATE, DISCORD_SAMPLE_RATE)
        expected_samples = 160 * DISCORD_SAMPLE_RATE // NIM_SAMPLE_RATE
        actual_samples = len(result) // 2
        assert actual_samples == expected_samples


class TestPcmWavRoundtrip:
    def test_roundtrip(self):
        """PCM → WAV → PCM 변환 후 데이터 동일해야 함"""
        original_pcm = make_sine_pcm(1600)  # 100ms @ 16kHz
        wav = AudioProcessor.pcm_to_wav(original_pcm)
        recovered_pcm, rate, channels = AudioProcessor.wav_to_pcm(wav)

        assert rate == NIM_SAMPLE_RATE
        assert channels == 1
        assert recovered_pcm == original_pcm

    def test_wav_has_valid_header(self):
        """WAV bytes가 올바른 RIFF 헤더를 가져야 함"""
        pcm = make_pcm(1600)
        wav = AudioProcessor.pcm_to_wav(pcm)
        assert wav[:4] == b"RIFF"
        assert wav[8:12] == b"WAVE"


class TestCalculateRms:
    def test_silence_is_zero(self):
        silence = make_pcm(160, value=0)
        assert AudioProcessor.calculate_rms(silence) == 0.0

    def test_loud_signal_has_rms(self):
        loud = make_pcm(160, value=10000)
        assert AudioProcessor.calculate_rms(loud) > 0

    def test_empty_returns_zero(self):
        assert AudioProcessor.calculate_rms(b"") == 0.0


class TestDiscordToNimConversion:
    def test_discord_pcm_to_nim_wav_produces_wav(self):
        """Discord PCM(48kHz, stereo) → NIM WAV(16kHz, mono)"""
        discord_pcm = make_sine_pcm(4800, channels=2)  # 100ms @ 48kHz, stereo
        nim_wav = AudioProcessor.discord_pcm_to_nim_wav(discord_pcm)

        # WAV 헤더 확인
        assert nim_wav[:4] == b"RIFF"

        # 샘플레이트 확인
        _, rate, channels = AudioProcessor.wav_to_pcm(nim_wav)
        assert rate == NIM_SAMPLE_RATE
        assert channels == 1
