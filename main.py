import discord
from discord.ext import commands
import logging
from dotenv import load_dotenv
import os
import json
from datetime import datetime, timedelta
import random as rd
from discord import app_commands

load_dotenv()
token = os.getenv("DISCORD_TOKEN")

handler = logging.FileHandler(filename="discord.log", encoding="utf-8", mode="w")
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_data.json")

if os.path.exists(DATA_FILE) and os.path.getsize(DATA_FILE) > 0:
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        try:
            users = json.load(f)
        except json.JSONDecodeError:
            users = {}
else:
    users = {}

def save_data():
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=4)

def sync_user(member):
    if member.bot:
        return False

    roles = [role.id for role in member.roles if not role.is_default()]

    if member.name not in users:
        users[member.name] = {
            "user_id": member.id,
            "xp": 0,
            "level": 1,
            "cash": 10000,
            "streak": 0,
            "last_daily": "",
            "warning": 0,
            "roles": roles,
        }
        return True

    updated = False
    if users[member.name].get("user_id") != member.id:
        users[member.name]["user_id"] = member.id
        updated = True
    if "last_daily" not in users[member.name]:
        users[member.name]["last_daily"] = ""
        updated = True
    if "warning" not in users[member.name]:
        users[member.name]["warning"] = 0
        updated = True
    if users[member.name].get("roles") != roles:
        users[member.name]["roles"] = roles
        updated = True

    return updated


bot = commands.Bot(command_prefix="!", intents=intents)

# ON READY
@bot.event
async def on_ready():
    print(f"Bot {bot.user.name} is ready.")
    changed = False

    for guild in bot.guilds:
        for member in guild.members:
            if sync_user(member):
                changed = True
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)

    if changed:
        save_data()

# USER DATA JSON
@bot.event
async def on_member_join(member):
    if member.name in users:
        print(f"User {member.name} is already exist in data file.")
        if sync_user(member):
            save_data()
    elif sync_user(member):
        save_data()

@bot.tree.command(name="daily", description="Claim your daily reward")
async def daily(interaction: discord.Interaction):
    member = interaction.user
    sync_user(member)

    today = datetime.now().strftime("%Y-%m-%d")
    user = users[member.name]

    if user.get("last_daily") == today:
        await interaction.response.send_message("You already claimed your daily reward today.", ephemeral=True)
        return

    cash = rd.randrange(1000, 10000, 1000)
    user["cash"] += cash
    user["streak"] += 1
    user["last_daily"] = today
    save_data()

    await interaction.response.send_message(f"Claimed {cash} cash! Streak: {user['streak']}", ephemeral=True)

#LEADERBAORD
@bot.tree.command(name="leaderboard", description="Show the top 10 users by XP or Cash")
@app_commands.describe(category="Choose leaderboard category")
@app_commands.choices(category=[
    app_commands.Choice(name="XP", value="xp"),
    app_commands.Choice(name="Cash", value="cash"),
])
async def leaderboard(interaction: discord.Interaction, category: app_commands.Choice[str]):
    if not users:
        await interaction.response.send_message("No user data available yet.", ephemeral=True)
        return

    sort_key = category.value
    sorted_users = sorted(
        users.items(),
        key=lambda item: item[1].get(sort_key, 0),
        reverse=True
    )[:10]

    lines = []
    for index, (name, data) in enumerate(sorted_users, start=1):
        if sort_key == "xp":
            lines.append(f"**{index}. {name}** — Level `{data.get('level', 1)}` (`{data.get('xp', 0)}` XP)")
        else:
            lines.append(f"**{index}. {name}** — Cash: `{data.get('cash', 0)}`")

    embed = discord.Embed(
        title=f"Server Leaderboard — {category.name}",
        description="\n".join(lines),
        color=discord.Color.gold()
    )

    await interaction.response.send_message(embed=embed)

# BAN WORDS
@bot.event
async def on_message(message):
    if message.author == bot.user or message.author.bot:
        return
    
    if "fuck" in message.content.lower():
        await message.delete()
        member = message.author
        sync_user(member)

        match users[member.name].get("warning", 0):
            case 0:
                try:
                    await member.send("You have typed the forbidden word in the server. This is your warning. Please do not attempt this again.")
                except discord.Forbidden:
                    await message.channel.send(f"{member.mention} You have typed the forbidden word in the server. This is your warning. Please do not attempt this again.", delete_after=5)
                users[member.name]["warning"] += 1
                save_data()
            case 1:
                try:
                    await member.send("You have been timed out for 10 minutes for typing the forbidden word again.")
                except discord.Forbidden:
                    await message.channel.send(f"{member.mention} has been timed out for 10 minutes.", delete_after=5)
                await member.timeout(timedelta(minutes=10), reason="Forbidden word")
                users[member.name]["warning"] += 1
                save_data()
            case _:
                try:
                    await member.send("You have been banned from the server for repeated forbidden words.")
                except discord.Forbidden:
                    pass
                await member.ban(reason="Forbidden word")

    await bot.process_commands(message)



bot.run(token, log_handler=handler, log_level=logging.DEBUG)
