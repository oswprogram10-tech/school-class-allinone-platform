FROM node:24-bookworm-slim AS games
WORKDIR /app
COPY ["교사용_프로그램/pico/", "/app/교사용_프로그램/pico/"]
COPY ["교사용_프로그램/edu-runner-3d/", "/app/교사용_프로그램/edu-runner-3d/"]
RUN npm ci --omit=dev --prefix /app/교사용_프로그램/pico \
    && npm ci --omit=dev --prefix /app/교사용_프로그램/edu-runner-3d

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 THINKGROW_ENV=cloud PORT=8080
WORKDIR /app
RUN useradd --create-home --uid 10001 app
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-kor \
    libstdc++6 \
    ca-certificates osslsigncode apksigner clamav clamav-freshclam \
    && rm -rf /var/lib/apt/lists/*
RUN mkdir -p /var/lib/clamav && chown app:app /var/lib/clamav
ENV THINKGROW_OSSLSIGNCODE=/usr/bin/osslsigncode THINKGROW_APKSIGNER=/usr/bin/apksigner \
    THINKGROW_CODE_SIGNING_CA=/etc/ssl/certs/ca-certificates.crt \
    THINKGROW_CLAMSCAN=/usr/bin/clamscan THINKGROW_CLAMAV_DATABASE=/var/lib/clamav
COPY cloud/ /app/cloud/
RUN sed -i 's/\r$//' /app/cloud/security-entrypoint.sh
RUN pip install --no-cache-dir --disable-pip-version-check -r /app/cloud/requirements.txt
COPY version.json /app/version.json
COPY ["experiments/eduworld-3d-prototype/", "/app/experiments/eduworld-3d-prototype/"]
COPY --from=games /usr/local/bin/node /usr/local/bin/node
COPY --from=games /app/ /app/
COPY ["교사용_프로그램/alley8/", "/app/교사용_프로그램/alley8/"]
COPY ["교사용_프로그램/donut/", "/app/교사용_프로그램/donut/"]
COPY ["학생용_프로그램/alley8/", "/app/학생용_프로그램/alley8/"]
COPY ["학생용_프로그램/donut/", "/app/학생용_프로그램/donut/"]
COPY ["학생용_프로그램/pico/", "/app/학생용_프로그램/pico/"]
COPY ["서버/classroom_security.js", "/app/서버/classroom_security.js"]
COPY ["게임_서버/game_gateway.js", "/app/게임_서버/game_gateway.js"]
COPY ["교사용_프로그램/qrcode.min.js", "/app/교사용_프로그램/qrcode.min.js"]
RUN mkdir -p /tmp/tg-entry-check \
    && printf '#!/bin/sh\nexit 0\n' > /tmp/tg-entry-check/freshclam \
    && chmod +x /tmp/tg-entry-check/freshclam \
    && PATH="/tmp/tg-entry-check:$PATH" /bin/sh /app/cloud/security-entrypoint.sh \
       /usr/local/bin/python -c "import sys; assert sys.argv[1] == 'sentinel'" sentinel \
    && rm -r /tmp/tg-entry-check \
    && node --check /app/cloud/games_runtime.js
USER app
ENTRYPOINT ["/bin/sh", "/app/cloud/security-entrypoint.sh"]
EXPOSE 8080
CMD ["node", "cloud/games_runtime.js"]
