import os
import asyncio
import discord
from discord import app_commands
from discord.ext import tasks, commands
from playwright.async_api import async_playwright
import datetime
from flask import Flask
from threading import Thread

# --- 1. KEEP-ALIVE SERVER (FOR RENDER) ---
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

# --- 2. BOT CONFIGURATION ---
DISCORD_TOKEN = os.environ.get('DISCORD_TOKEN') 
CHANNEL_ID = 123456789012345678  # <--- PASTE YOUR DISCORD CHANNEL ID HERE

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

tracked_movies = set(["Moana"])  # The default watchlist
notified_movies = set()          # Prevents alert spam

# --- 3. SCRAPING FUNCTIONS ---
async def fetch_movie_list(url):
    """Scraper fixed to properly wait for React/JavaScript to load the movie data."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True, 
            args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
        )
        context = await browser.new_context(
            # Adding a standard user agent helps prevent being blocked by security checks
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        async def route_interceptor(route):
            # We still block heavy images to save memory, but allow scripts (JS) to run
            if route.request.resource_type in ["image", "media", "font"]:
                await route.abort()
            else:
                await route.continue_()
                
        await context.route("**/*", route_interceptor)
        
        page = await context.new_page()
        movies = []
        try:
            # CHANGED: "networkidle" ensures the bot waits until all React API data is loaded
            await page.goto(url, wait_until="networkidle", timeout=60000)
            
            # Wait specifically for the text to populate on the page
            await page.wait_for_timeout(3000) 
            
            elements = await page.locator("h3, h4, .movie-title, .movie-name").all_inner_texts()
            movies = list(set([e.strip() for e in elements if len(e.strip()) > 2]))
        except Exception as e:
            print(f"Error fetching movies from {url}: {e}")
        
        await browser.close()
        return movies


async def check_movie_live(target_movie):
    """Checker fixed to properly wait for React/JavaScript."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True, 
            args=['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        async def route_interceptor(route):
            if route.request.resource_type in ["image", "media", "font"]:
                await route.abort()
            else:
                await route.continue_()
                
        await context.route("**/*", route_interceptor)
        
        page = await context.new_page()
        found = False
        
        try:
            # CHANGED to networkidle
            await page.goto("https://www.cineplexbd.com/show-time", wait_until="networkidle", timeout=60000)
            await page.wait_for_timeout(3000)
            
            content = await page.content()
            if target_movie.lower() in content.lower():
                found = True
        except Exception as e:
            print(f"Scraper error for {target_movie}: {e}")
            
        await browser.close()
        return found
# --- 4. DISCORD SLASH COMMANDS ---
@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}')
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash command(s)")
    except Exception as e:
        print(f"Failed to sync slash commands: {e}")
        
    if not background_tracker.is_running():
        background_tracker.start()

@bot.tree.command(name="available_movies", description="List movies currently showing on Star Cineplex")
async def available_movies(interaction: discord.Interaction):
    await interaction.response.defer() # Tells Discord to wait while the bot scrapes
    
    movies = await fetch_movie_list("https://www.cineplexbd.com/show-time")
    
    if movies:
        movie_text = "\n".join([f"🎬 **{m}**" for m in movies[:15]])
        embed = discord.Embed(title="🟢 Currently Showing", description=movie_text, color=discord.Color.green())
    else:
        embed = discord.Embed(title="🟢 Currently Showing", description="Could not load available movies.", color=discord.Color.red())
        
    await interaction.followup.send(embed=embed)

@bot.tree.command(name="upcoming_movies", description="List upcoming movies coming soon to Star Cineplex")
async def upcoming_movies(interaction: discord.Interaction):
    await interaction.response.defer()
    
    # Target the upcoming/coming-soon route
    movies = await fetch_movie_list("https://www.cineplexbd.com/coming-soon")
    
    if movies:
        movie_text = "\n".join([f"⏳ **{m}**" for m in movies[:15]])
        embed = discord.Embed(title="🍿 Coming Soon", description=movie_text, color=discord.Color.orange())
    else:
        embed = discord.Embed(title="🍿 Coming Soon", description="Check the main website for upcoming releases.", color=discord.Color.red())
        
    await interaction.followup.send(embed=embed)

@bot.tree.command(name="watch", description="Add a movie to your tracking list")
@app_commands.describe(movie_name="The name of the movie you want to track")
async def watch(interaction: discord.Interaction, movie_name: str):
    tracked_movies.add(movie_name.strip())
    embed = discord.Embed(
        title="🎯 Watchlist Updated",
        description=f"Now monitoring for **{movie_name}**.",
        color=discord.Color.blue()
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="unwatch", description="Remove a movie from your tracking list")
@app_commands.describe(movie_name="The name of the movie to stop tracking")
async def unwatch(interaction: discord.Interaction, movie_name: str):
    matched = [m for m in tracked_movies if m.lower() == movie_name.lower()]
    if matched:
        for m in matched:
            tracked_movies.remove(m)
            notified_movies.discard(m)
        await interaction.response.send_message(f"🗑️ Removed **{matched[0]}** from the watchlist.")
    else:
        await interaction.response.send_message(f"❌ **{movie_name}** is not in your watchlist.", ephemeral=True)

@bot.tree.command(name="watchlist", description="See what movies the bot is currently tracking")
async def watchlist(interaction: discord.Interaction):
    if not tracked_movies:
        await interaction.response.send_message("🔍 Your watchlist is empty. Use `/watch` to add movies.")
        return
        
    movie_list = "\n".join([f"• **{m}**" for m in tracked_movies])
    embed = discord.Embed(title="📋 Active Watchlist", description=movie_list, color=discord.Color.purple())
    await interaction.response.send_message(embed=embed)

# --- 5. AUTOMATED TICKET ALERTS ---
@tasks.loop(minutes=5.0)
async def background_tracker():
    channel = bot.get_channel(CHANNEL_ID)
    if not channel or not tracked_movies:
        return

    for movie in list(tracked_movies):
        is_live = await check_movie_live(movie)
        
        if is_live and movie not in notified_movies:
            notified_movies.add(movie)
            
            embed = discord.Embed(
                title="🚨 TICKETS ARE LIVE! 🚨",
                description=f"Showtimes for **{movie}** are now open on Star Cineplex!",
                color=discord.Color.brand_green()
            )
            embed.add_field(name="Book Now", value="[**Click here to go to the ticket portal**](https://ticket.cineplexbd.com/)")
            
            await channel.send(content=f"@everyone 🚨 **TICKET ALERT: {movie.upper()}** 🚨", embed=embed)

# --- 6. START BOT ---
if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("❌ ERROR: DISCORD_TOKEN missing!")
    else:
        keep_alive()
        bot.run(DISCORD_TOKEN)
