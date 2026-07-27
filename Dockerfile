FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

WORKDIR /app
COPY . /app

# Directly install all required packages
RUN pip install --no-cache-dir discord.py playwright flask

CMD ["python", "cineplex_bot.py"]
