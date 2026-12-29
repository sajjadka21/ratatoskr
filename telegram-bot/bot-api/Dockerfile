FROM debian:bookworm-slim AS build

ARG BOT_API_REF=master
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates cmake g++ git gperf make libssl-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --recursive https://github.com/tdlib/telegram-bot-api.git /src \
    && cd /src \
    && git checkout "${BOT_API_REF}" \
    && git submodule update --init --recursive
WORKDIR /src/build
RUN cmake -DCMAKE_BUILD_TYPE=Release .. \
    && cmake --build . --target install --parallel 2

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl libssl3 zlib1g \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --create-home botapi \
    && mkdir -p /data/api-state /data/api-files /data/api-tmp \
    && mkdir -p /bot-temp \
    && chown -R 1000:1000 /data /bot-temp

COPY --from=build /usr/local/bin/telegram-bot-api /usr/local/bin/telegram-bot-api
WORKDIR /data/api-state
USER 1000:1000
ENTRYPOINT ["telegram-bot-api"]
CMD ["--local", "--http-ip-address=0.0.0.0", "--http-port=8081", "--dir=/data/api-state", "--files-dir=/data/api-files", "--temp-dir=/tmp"]
