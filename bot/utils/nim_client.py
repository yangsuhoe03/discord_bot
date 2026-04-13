"""NVIDIA NIM API 클라이언트 (nvidia/nemotron-voicechat)"""

import asyncio
import base64
import os
from typing import Optional

import httpx

# NIM API 설정
BASE_URL = "https://integrate.api.nvidia.com/v1"
MODEL = "nvidia/nemotron-voicechat"
MAX_CONCURRENT_REQUESTS = 10  # Rate limit 여유 (40 req/min)
REQUEST_TIMEOUT = 30.0

DEFAULT_PERSONA = (
    "You are a friendly companion who enjoys casual conversation. "
    "You speak naturally, use informal language, and respond concisely. "
    "You are interested in games, technology, and everyday topics. "
    "Keep responses short and conversational, as if chatting with a friend."
)


class NIMAPIError(Exception):
    """NIM API 호출 오류"""


class NIMClient:
    """
    NVIDIA NIM nemotron-voicechat API 클라이언트.

    오디오(WAV)를 입력받아 오디오(WAV) 응답을 반환한다.
    OpenAI 호환 chat completions 엔드포인트를 사용하며,
    오디오는 base64로 인코딩된 content block으로 전달한다.
    """

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        self._client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=REQUEST_TIMEOUT,
        )

    async def send_audio_message(
        self,
        audio_wav: bytes,
        persona_prompt: str = DEFAULT_PERSONA,
        history: Optional[list[dict[str, str]]] = None,
    ) -> bytes:
        """
        WAV 오디오를 nemotron-voicechat에 전송하고 응답 WAV bytes 반환.

        Args:
            audio_wav: 사용자 발화 WAV bytes (16kHz, mono 권장)
            persona_prompt: 시스템 프롬프트 (봇 성격 정의)
            history: 이전 대화 히스토리 (role/content 딕셔너리 목록)

        Returns:
            응답 오디오 WAV bytes

        Raises:
            NIMAPIError: API 호출 실패 또는 응답 파싱 실패
        """
        if history is None:
            history = []

        audio_b64 = base64.b64encode(audio_wav).decode("utf-8")

        messages: list[dict] = [
            {"role": "system", "content": persona_prompt},
            *history,
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": audio_b64,
                            "format": "wav",
                        },
                    }
                ],
            },
        ]

        payload = {
            "model": MODEL,
            "messages": messages,
            "modalities": ["audio"],
            "audio": {
                "format": "wav",
            },
            "max_tokens": 1024,
        }

        async with self._semaphore:
            try:
                response = await self._client.post(
                    "/chat/completions",
                    json=payload,
                )
            except httpx.TimeoutException as e:
                raise NIMAPIError(f"API 타임아웃: {e}") from e
            except httpx.RequestError as e:
                raise NIMAPIError(f"API 요청 오류: {e}") from e

        if response.status_code != 200:
            raise NIMAPIError(
                f"API 오류 {response.status_code}: {response.text[:500]}"
            )

        try:
            data = response.json()
        except Exception as e:
            raise NIMAPIError(f"응답 JSON 파싱 실패: {e}") from e

        return self._extract_audio(data)

    def _extract_audio(self, response_data: dict) -> bytes:
        """
        API 응답에서 WAV bytes 추출.

        NVIDIA NIM은 응답 포맷이 모델마다 다를 수 있으므로
        여러 포맷을 순서대로 시도한다.
        """
        try:
            choice = response_data["choices"][0]
            message = choice["message"]

            # 포맷 1: message.audio.data (OpenAI 오디오 응답 표준)
            if "audio" in message and "data" in message["audio"]:
                return base64.b64decode(message["audio"]["data"])

            # 포맷 2: content 배열 내 audio 블록
            content = message.get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") in ("audio", "output_audio"):
                        audio_data = block.get("data") or block.get("audio", {}).get("data")
                        if audio_data:
                            return base64.b64decode(audio_data)

            # 포맷 3: content가 문자열인 경우 (텍스트 전용 응답 → 오류)
            if isinstance(content, str):
                raise NIMAPIError(
                    f"텍스트 응답만 받았습니다. 모델이 오디오를 지원하지 않을 수 있습니다. "
                    f"응답: {content[:200]}"
                )

            raise NIMAPIError(
                f"오디오 응답을 찾을 수 없습니다. "
                f"전체 응답: {str(response_data)[:500]}"
            )

        except (KeyError, IndexError) as e:
            raise NIMAPIError(
                f"응답 구조 파싱 실패: {e}. 응답: {str(response_data)[:500]}"
            ) from e

    async def close(self) -> None:
        """HTTP 클라이언트 종료"""
        await self._client.aclose()
