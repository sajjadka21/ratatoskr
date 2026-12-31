FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY core.py cache.py messages.py bot.py dashboard.py ./

RUN useradd --create-home --system bot \
    && mkdir /data \
    && chown bot:bot /data
USER bot
CMD ["python", "bot.py"]
