FROM python:3.10-slim

RUN apt-get update && apt-get install -y \
    libglib2.0-0 libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 \
    libcups2 libdrm2 libdbus-1-3 libexpat1 libfontconfig1 libgbm1 \
    libasound2 libpango-1.0-0 libc6 libstdc++6 zlib1g \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

RUN pip install --no-cache-dir -r requirements.txt
RUN playwright install chromium

CMD ["python", "cineplex_bot.py"]