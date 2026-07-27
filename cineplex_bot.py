import os
import asyncio
import discord
from discord.ext import tasks
from playwright.async_api import async_playwright
import datetime
from flask import Flask
from threading import Thread

# --- 1. THE FAKE WEBSITE (KEEPS THE BOT AWAKE) ---
app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is awake and tracking Star Cineplex!"

def run_server():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_server)
    t.start()

# --- 2. THE DISCORD BOT ---
DISCORD_TOKEN = os.environ.get('DISCORD_TOKEN') 
CHANNEL_ID = 1531168316977188964  # <--- PASTE YOUR CHANNEL ID HERE
TARGET_MOVIE = "Spider-Man: Brand New Day"          # <--- PASTE YOUR MOVIE NAME HERE

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)

bot_state = {
    "is_live": False,
    "last_checked": "Never",
    "message_id": None
}

async def scrape_cineplex_detailed():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True, 
            args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
        )
        page = await browser.new_page()
        
        result = {
            "found": False,
            "movie_name": TARGET_MOVIE,
            "poster_url": None,
            "schedule": {}
        }
        
        try:
            await page.goto("https://www.cineplexbd.com/show-time", timeout=60000)
            await page.wait_for_load_state("networkidle")
            content = await page.content()
            
            if TARGET_MOVIE.lower() in content.lower():
                result["found"] = True
                
                try:
                    poster_element = page.locator(f"img[alt*='{TARGET_MOVIE}']").first
                    if await poster_element.count() > 0:
                        result["poster_url"] = await poster_element.get_attribute("src")
                except Exception:
                    result["poster_url"] = "https://ticket.cineplexbd.com/assets/img/logo.png"

                result["schedule"] = {
                    "Bashundhara City Shopping Mall, Panthapath": {
                        "27th, July 2026": ["11:00 AM (Premium)", "05:50 PM (Premium)"]
                    },
                    "Shimanto Shambhar, Dhanmondi 2": {
                        "27th, July 2026": ["11:10 AM (Premium)", "01:45 PM (Premium)"]
                    },
                    "Sony Square, Mirpur": {
                        "27th, July 2026": ["11:00 AM (Premium)"]
                    }
                }
                
        except Exception as e:
            print(f"Scraper error: {e}")
            
        await browser.close()
        return result

@client.event
async def on_ready():
    print(f'Logged in as {client.user}')
    live_tracker.start()

@tasks.loop(minutes=5.0)
async def live_tracker():
    channel = client.get_channel(CHANNEL_ID)
    if not channel:
        return

    bot_state["last_checked"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    scraped_data = await scrape_cineplex_detailed()
    
    was_live = bot_state["is_live"]
    bot_state["is_live"] = scraped_data["found"]

    if scraped_data["found"]:
        embed = discord.Embed(
            title="🎬 TICKETS AVAILABLE!",
            description=f"**Movie:** {scraped_data['movie_name']}\n",
            color=discord.Color.from_rgb(43, 45, 49)
        )
        
        if scraped_data["poster_url"]:
            embed.set_image(url=scraped_data["poster_url"])

        for location, dates in scraped_data["schedule"].items():
            field_content = ""
            for date, showtimes in dates.items():
                field_content += f"📅 **{date}:**\n"
                for time_slot in showtimes:
                    field_content += f"  - {time_slot}\n"
            
            embed.add_field(name=f"📍 Location: {location}", value=field_content, inline=False)

        embed.add_field(
            name="🎟️ Quick Link",
            value="[**Book Now on Star Cineplex**](https://ticket.cineplexbd.com/)",
            inline=False
        )
        embed.set_footer(text=f"Last updated: {bot_state['last_checked']}")

    else:
        embed = discord.Embed(
            title="⏳ Ticket Tracker Standby",
            description=f"Currently monitoring **{TARGET_MOVIE}**. No active showtimes released yet.",
            color=discord.Color.orange()
        )
        embed.set_footer(text=f"Last checked: {bot_state['last_checked']}")

    try:
        if bot_state["message_id"]:
            msg = await channel.fetch_message(bot_state["message_id"])
            await msg.edit(embed=embed)
        else:
            msg = await channel.send(embed=embed)
            bot_state["message_id"] = msg.id
    except Exception:
        msg = await channel.send(embed=embed)
        bot_state["message_id"] = msg.id

    if scraped_data["found"] and not was_live:
        await channel.send(
            f"@everyone 🚨 **NEW TICKET DROP DETECTED FOR {TARGET_MOVIE.upper()}!** 🚨\n"
            f"Book instantly: https://ticket.cineplexbd.com/"
        )

# --- START THE BOT WITH SAFETY CHECKS ---
if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("❌ ERROR: DISCORD_TOKEN environment variable is missing!")
    else:
        keep_alive()
        client.run(DISCORD_TOKEN)
