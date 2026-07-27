# Use the official Playwright image that already has browsers built-in
FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

WORKDIR /app
COPY . /app

# Install our Python packages
RUN pip install --no-cache-dir -r requirements.txt

# Run the bot
CMD ["python", "cineplex_bot.py"]
