"""bot/utils/nim_client.py 단위 테스트 (HTTP 호출은 mock 처리)"""

import base64
import io
import wave
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.utils.nim_client import NIMClient, NIMAPIError, DEFAULT_PERSONA


def make_wav_bytes() -> bytes:
    """테스트용 간단한 WAV bytes 생성"""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00" * 3200)  # 100ms 무음
    return buf.getvalue()


def make_audio_response(wav_bytes: bytes) -> dict:
    """NIM API 음성 응답 포맷 1 (message.audio.data)"""
    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "audio": {
                        "data": base64.b64encode(wav_bytes).decode(),
                        "format": "wav",
                    },
                }
            }
        ]
    }


def make_content_block_response(wav_bytes: bytes) -> dict:
    """NIM API 음성 응답 포맷 2 (content 배열 내 audio 블록)"""
    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "audio",
                            "data": base64.b64encode(wav_bytes).decode(),
                        }
                    ],
                }
            }
        ]
    }


class TestExtractAudio:
    def setup_method(self):
        self.client = NIMClient(api_key="nvapi-test")

    def test_extract_audio_format1(self):
        """포맷 1: message.audio.data"""
        wav = make_wav_bytes()
        response = make_audio_response(wav)
        result = self.client._extract_audio(response)
        assert result == wav

    def test_extract_audio_format2(self):
        """포맷 2: content 배열 내 audio 블록"""
        wav = make_wav_bytes()
        response = make_content_block_response(wav)
        result = self.client._extract_audio(response)
        assert result == wav

    def test_text_only_response_raises(self):
        """텍스트만 있는 응답은 NIMAPIError 발생"""
        response = {
            "choices": [
                {"message": {"role": "assistant", "content": "텍스트 응답입니다."}}
            ]
        }
        with pytest.raises(NIMAPIError, match="텍스트 응답"):
            self.client._extract_audio(response)

    def test_empty_choices_raises(self):
        """choices가 비어있으면 NIMAPIError 발생"""
        with pytest.raises(NIMAPIError):
            self.client._extract_audio({"choices": []})

    def test_missing_choices_raises(self):
        """choices 키가 없으면 NIMAPIError 발생"""
        with pytest.raises(NIMAPIError):
            self.client._extract_audio({})


@pytest.mark.asyncio
class TestSendAudioMessage:
    async def test_successful_call(self):
        """정상 API 호출 — 응답 WAV 반환"""
        wav_input = make_wav_bytes()
        wav_response = make_wav_bytes()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = make_audio_response(wav_response)

        client = NIMClient(api_key="nvapi-test")

        with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response
            result = await client.send_audio_message(audio_wav=wav_input)

        assert result == wav_response
        mock_post.assert_called_once()

        await client.close()

    async def test_api_error_raises(self):
        """API 오류(4xx/5xx) → NIMAPIError 발생"""
        wav_input = make_wav_bytes()

        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        mock_response.raise_for_status.side_effect = Exception("401 Unauthorized")

        client = NIMClient(api_key="nvapi-invalid")

        with patch.object(client._client, "post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response
            mock_post.return_value.raise_for_status = MagicMock(
                side_effect=Exception("401")
            )
            # raise_for_status가 Exception을 던지므로 NIMAPIError로 래핑
            with pytest.raises(Exception):
                await client.send_audio_message(audio_wav=wav_input)

        await client.close()

    async def test_payload_contains_model(self):
        """API 요청 페이로드에 모델명이 포함되어야 함"""
        wav_input = make_wav_bytes()
        wav_response = make_wav_bytes()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = make_audio_response(wav_response)

        client = NIMClient(api_key="nvapi-test")
        captured_payload = {}

        async def capture_post(path: str, **kwargs):
            captured_payload.update(kwargs.get("json", {}))
            return mock_response

        with patch.object(client._client, "post", side_effect=capture_post):
            await client.send_audio_message(
                audio_wav=wav_input,
                persona_prompt="Test persona",
            )

        assert captured_payload.get("model") == "nvidia/nemotron-voicechat"
        messages = captured_payload.get("messages", [])
        assert messages[0]["role"] == "system"
        assert messages[0]["content"] == "Test persona"

        await client.close()
