"""일반 슬래시 커맨드: /persona, /status"""

import discord
from discord.ext import commands
from discord.commands import slash_command, Option

from bot.utils.nim_client import DEFAULT_PERSONA


class CommandsCog(commands.Cog):
    """페르소나 변경, 상태 확인 커맨드"""

    def __init__(self, bot: discord.Bot) -> None:
        self._bot = bot

    @slash_command(name="persona", description="봇의 성격(페르소나)을 변경합니다")
    async def persona(
        self,
        ctx: discord.ApplicationContext,
        description: Option(str, "새 페르소나 설명 (영어 권장)", required=True),
    ) -> None:
        voice_cog = self._bot.cogs.get("VoiceCog")
        if not voice_cog:
            await ctx.respond("VoiceCog를 찾을 수 없습니다.", ephemeral=True)
            return

        voice_cog.set_persona(ctx.guild_id, description)
        await ctx.respond(
            f"페르소나가 변경되었습니다. 대화 히스토리도 초기화됩니다.\n```\n{description}\n```"
        )

    @slash_command(name="persona_reset", description="봇의 페르소나를 기본값으로 초기화합니다")
    async def persona_reset(self, ctx: discord.ApplicationContext) -> None:
        voice_cog = self._bot.cogs.get("VoiceCog")
        if not voice_cog:
            await ctx.respond("VoiceCog를 찾을 수 없습니다.", ephemeral=True)
            return

        voice_cog.set_persona(ctx.guild_id, DEFAULT_PERSONA)
        await ctx.respond("페르소나가 기본값으로 초기화되었습니다.")

    @slash_command(name="status", description="봇의 현재 상태를 확인합니다")
    async def status(self, ctx: discord.ApplicationContext) -> None:
        voice_cog = self._bot.cogs.get("VoiceCog")
        if not voice_cog:
            await ctx.respond("VoiceCog를 찾을 수 없습니다.", ephemeral=True)
            return

        info = voice_cog.get_status(ctx.guild_id)

        color = discord.Color.green() if info["connected"] else discord.Color.red()
        embed = discord.Embed(title="봇 상태", color=color)

        embed.add_field(
            name="연결 상태",
            value="연결됨" if info["connected"] else "미연결",
            inline=True,
        )
        embed.add_field(
            name="채널",
            value=info["channel"] or "—",
            inline=True,
        )

        if info["latency"] is not None:
            embed.add_field(
                name="레이턴시",
                value=f"{info['latency'] * 1000:.1f}ms",
                inline=True,
            )

        embed.add_field(
            name="재생 중",
            value="예" if info.get("is_playing") else "아니오",
            inline=True,
        )
        embed.add_field(
            name="AI 모델",
            value="nvidia/nemotron-voicechat",
            inline=False,
        )

        await ctx.respond(embed=embed)
