FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core.py messages.py storage.py bot.py logout_for_local_api.py ./
RUN useradd --uid 1000 --create-home bot && mkdir -p /data /bot-temp && chown -R bot:bot /data /bot-temp
ENV TMPDIR=/bot-temp
USER bot
CMD ["python", "bot.py"]
