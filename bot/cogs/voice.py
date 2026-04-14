"""음성채널 입장/퇴장 및 실시간 음성 대화 처리"""

import asyncio
import io
import os
from collections import deque

import discord
from discord.ext import commands
from discord.commands import slash_command

from bot.utils.audio import VoiceAudioSink, AudioProcessor
from bot.utils.nim_client import NIMClient, NIMAPIError, DEFAULT_PERSONA


class VoiceCog(commands.Cog):
    """음성채널 관련 커맨드 및 오디오 파이프라인 관리"""

    def __init__(self, bot: discord.Bot) -> None:
        self._bot = bot
        api_key = os.getenv("NVIDIA_API_KEY", "")
        self._nim = NIMClient(api_key=api_key)

        # 길드 ID → 상태
        self._voice_clients: dict[int, discord.VoiceClient] = {}
        self._sinks: dict[int, VoiceAudioSink] = {}
        self._personas: dict[int, str] = {}
        self._histories: dict[int, deque[dict[str, str]]] = {}
        self._play_queues: dict[int, asyncio.Queue[bytes]] = {}
        self._play_tasks: dict[int, asyncio.Task] = {}

    # ─── 슬래시 커맨드 ────────────────────────────────────────────────

    @slash_command(name="join", description="봇을 음성채널에 입장시킵니다")
    async def join(self, ctx: discord.ApplicationContext) -> None:
        if not ctx.author.voice:
            await ctx.respond("먼저 음성채널에 입장해 주세요.", ephemeral=True)
            return

        guild_id = ctx.guild_id
        channel = ctx.author.voice.channel

        if guild_id in self._voice_clients:
            await ctx.respond("이미 음성채널에 있습니다.", ephemeral=True)
            return

        await ctx.defer()
        print(f"[join] defer 완료, 음성채널 연결 시작: {channel.name}")

        try:
            voice_client = await channel.connect()
        except Exception as e:
            print(f"[join] channel.connect() 실패: {type(e).__name__}: {e}")
            raise

        print(f"[join] channel.connect() 완료")
        self._voice_clients[guild_id] = voice_client
        self._histories[guild_id] = deque(maxlen=20)
        self._play_queues[guild_id] = asyncio.Queue()

        # 재생 루프 시작
        self._play_tasks[guild_id] = asyncio.create_task(
            self._playback_loop(guild_id)
        )

        # AudioSink 등록 및 녹음 시작
        loop = asyncio.get_running_loop()

        async def _on_utterance(user_id: int, wav_bytes: bytes) -> None:
            await self._on_utterance(guild_id, user_id, wav_bytes)

        sink = VoiceAudioSink(loop=loop, utterance_callback=_on_utterance)
        self._sinks[guild_id] = sink

        async def _recording_done(sink: VoiceAudioSink, *args) -> None:
            # 녹음이 stop_recording()으로 종료될 때 호출 (사용 안 함)
            pass

        print(f"[join] _connected 이벤트 대기 중...")
        # threading.Event(_connected)가 set될 때까지 executor에서 대기
        connected = await loop.run_in_executor(
            None, voice_client._connected.wait, 15.0
        )
        print(f"[join] _connected.wait 결과: {connected}")
        if not connected:
            await self._disconnect(guild_id)
            await ctx.followup.send("음성채널 연결 확립 시간 초과. 다시 시도해 주세요.", ephemeral=True)
            return

        print(f"[join] start_recording 호출 중...")
        try:
            voice_client.start_recording(sink, _recording_done)
        except Exception as e:
            print(f"[join] start_recording 실패: {type(e).__name__}: {e}")
            raise

        print(f"[join] 완료, ctx.followup.send 호출")
        await ctx.followup.send(f"`{channel.name}` 채널에 입장했습니다. 말을 걸어보세요!")

    @slash_command(name="leave", description="봇을 음성채널에서 퇴장시킵니다")
    async def leave(self, ctx: discord.ApplicationContext) -> None:
        guild_id = ctx.guild_id

        if guild_id not in self._voice_clients:
            await ctx.respond("현재 음성채널에 없습니다.", ephemeral=True)
            return

        await self._disconnect(guild_id)
        await ctx.respond("음성채널에서 나갔습니다.")

    # ─── 내부 메서드 ──────────────────────────────────────────────────

    async def _disconnect(self, guild_id: int) -> None:
        """녹음 중지 + 재생 종료 + 채널 퇴장"""
        voice_client = self._voice_clients.pop(guild_id, None)
        if voice_client is None:
            return

        if voice_client.recording:
            voice_client.stop_recording()

        if voice_client.is_playing():
            voice_client.stop()

        await voice_client.disconnect()

        # 재생 태스크 취소
        task = self._play_tasks.pop(guild_id, None)
        if task and not task.done():
            task.cancel()

        self._sinks.pop(guild_id, None)
        self._histories.pop(guild_id, None)
        self._play_queues.pop(guild_id, None)

    async def _on_utterance(
        self, guild_id: int, user_id: int, wav_bytes: bytes
    ) -> None:
        """발화 완료 시 NIM API 호출 → 응답을 재생 큐에 추가"""
        voice_client = self._voice_clients.get(guild_id)
        if not voice_client:
            return

        persona = self._personas.get(guild_id, DEFAULT_PERSONA)
        history = list(self._histories.get(guild_id, []))

        print(f"[발화] 사용자 {user_id} — WAV {len(wav_bytes)} bytes → NIM API 호출")

        try:
            response_wav = await self._nim.send_audio_message(
                audio_wav=wav_bytes,
                persona_prompt=persona,
                history=history,
            )
        except NIMAPIError as e:
            print(f"[NIM 오류] {e}")
            return

        print(f"[응답] NIM → WAV {len(response_wav)} bytes")

        # 히스토리에 기록 (텍스트 표현)
        self._histories[guild_id].append({"role": "user", "content": "[음성 입력]"})
        self._histories[guild_id].append({"role": "assistant", "content": "[음성 응답]"})

        # 재생 큐에 추가
        queue = self._play_queues.get(guild_id)
        if queue:
            await queue.put(response_wav)

    async def _playback_loop(self, guild_id: int) -> None:
        """재생 큐를 순차적으로 처리하는 루프"""
        queue = self._play_queues[guild_id]
        loop = asyncio.get_event_loop()

        while True:
            try:
                wav_bytes = await queue.get()
            except asyncio.CancelledError:
                break

            voice_client = self._voice_clients.get(guild_id)
            if not voice_client:
                break

            try:
                # WAV를 BytesIO로 감싸 FFmpegPCMAudio에 전달
                audio_source = discord.FFmpegPCMAudio(
                    source=io.BytesIO(wav_bytes),
                    pipe=True,
                )

                done_event = asyncio.Event()

                def after_play(
                    error: Exception | None,
                    _event: asyncio.Event = done_event,
                    _loop: asyncio.AbstractEventLoop = loop,
                ) -> None:
                    if error:
                        print(f"[재생 오류] {error}")
                    _loop.call_soon_threadsafe(_event.set)

                voice_client.play(audio_source, after=after_play)
                await done_event.wait()

            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"[재생 오류] {e}")

    # ─── 외부에서 호출하는 상태 관리 메서드 ───────────────────────────

    def set_persona(self, guild_id: int, persona: str) -> None:
        self._personas[guild_id] = persona
        # 페르소나 변경 시 히스토리 초기화
        self._histories[guild_id] = deque(maxlen=20)

    def get_status(self, guild_id: int) -> dict:
        vc = self._voice_clients.get(guild_id)
        return {
            "connected": vc is not None,
            "channel": vc.channel.name if vc else None,
            "latency": vc.latency if vc else None,
            "is_playing": vc.is_playing() if vc else False,
        }

    async def cog_unload(self) -> None:
        # 모든 길드에서 퇴장
        for guild_id in list(self._voice_clients.keys()):
            await self._disconnect(guild_id)
        await self._nim.close()
