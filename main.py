"""Discord 음성 친구 봇 — 진입점"""

import os
import sys

import discord
from dotenv import load_dotenv

load_dotenv()

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY")

if not DISCORD_BOT_TOKEN:
    print("[오류] DISCORD_BOT_TOKEN이 .env 파일에 설정되지 않았습니다.")
    sys.exit(1)

if not NVIDIA_API_KEY:
    print("[오류] NVIDIA_API_KEY가 .env 파일에 설정되지 않았습니다.")
    sys.exit(1)

intents = discord.Intents.default()
intents.guilds = True
intents.voice_states = True
intents.message_content = True

bot = discord.Bot(intents=intents)


@bot.event
async def on_ready() -> None:
    print(f"봇 준비 완료: {bot.user} (ID: {bot.user.id})")
    print(f"참여 서버 수: {len(bot.guilds)}")
    for guild in bot.guilds:
        print(f"  - {guild.name} (ID: {guild.id})")


@bot.event
async def on_application_command_error(
    ctx: discord.ApplicationContext, error: Exception
) -> None:
    print(f"[커맨드 오류] {ctx.command}: {error}")
    await ctx.respond(f"오류가 발생했습니다: {error}", ephemeral=True)


def main() -> None:
    from bot.cogs.voice import VoiceCog
    from bot.cogs.commands import CommandsCog

    bot.add_cog(VoiceCog(bot))
    bot.add_cog(CommandsCog(bot))

    print("봇을 시작합니다...")
    bot.run(DISCORD_BOT_TOKEN)


if __name__ == "__main__":
    main()
