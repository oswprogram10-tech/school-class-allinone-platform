FROM node:24-bookworm-slim AS games
WORKDIR /app
COPY ["교사용_프로그램/pico/", "/app/교사용_프로그램/pico/"]
COPY ["교사용_프로그램/edu-runner-3d/", "/app/교사용_프로그램/edu-runner-3d/"]
RUN npm ci --omit=dev --prefix /app/교사용_프로그램/pico \
    && npm ci --omit=dev --prefix /app/교사용_프로그램/edu-runner-3d

# Scanner tooling for uploaded games. retire.js and its vulnerability list are
# fetched here, at build time only; the running service never needs the network
# for them. Tool versions are the newest releases at least 14 days old when this
# was written (see docs/third-party-scanners.md).
FROM node:24-bookworm-slim AS scanners
ARG RETIRE_VERSION=6.1.0
ARG RETIRE_REPO_URL=https://raw.githubusercontent.com/RetireJS/retire.js/master/repository/jsrepository-v5.json
RUN npm install --prefix /opt/retire --ignore-scripts --no-audit --no-fund retire@${RETIRE_VERSION} \
    && node -e "fetch(process.argv[1]).then(async (r) => { if (!r.ok) throw new Error('HTTP ' + r.status); \
const t = await r.text(); JSON.parse(t); if (t.length < 100000) throw new Error('repository too small'); \
require('fs').writeFileSync('/opt/retire/jsrepository.json', t); }).catch((e) => { console.error(e); process.exit(1); })" "$RETIRE_REPO_URL" \
    && node /opt/retire/node_modules/retire/lib/cli.js --version \
    && sha256sum /opt/retire/jsrepository.json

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
ARG GUARDDOG_VERSION=3.2.0
# GuardDog lives in its own virtualenv so its dependencies cannot collide with the API's.
RUN python -m venv /opt/guarddog \
    && /opt/guarddog/bin/pip install --no-cache-dir --disable-pip-version-check guarddog==${GUARDDOG_VERSION}
# GuardDog refreshes its popular-package lists inside its own package folder at
# start-up; warm them once at build time and let the runtime user write there, or
# the CLI exits with PermissionError and every review scan is "unavailable".
RUN (/opt/guarddog/bin/guarddog --version >/dev/null 2>&1 || true) \
    && find /opt/guarddog -type d -path "*guarddog/analyzer/metadata/resources" -exec chown -R app:app {} +
COPY --from=scanners /opt/retire /opt/retire
ENV THINKGROW_GUARDDOG=/opt/guarddog/bin/guarddog THINKGROW_NODE=/usr/local/bin/node \
    THINKGROW_RETIRE=/opt/retire/node_modules/retire/lib/cli.js \
    THINKGROW_RETIRE_REPO=/opt/retire/jsrepository.json
# Layer order: rarely changed, large layers first (Python deps, the 3 GB eduworld
# assets, engine builds), the often-edited cloud/ code last, so a code-only change
# reuses every layer above it instead of re-copying and re-exporting gigabytes.
COPY cloud/requirements.txt /app/cloud/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check -r /app/cloud/requirements.txt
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
COPY version.json /app/version.json
COPY cloud/ /app/cloud/
RUN sed -i 's/\r$//' /app/cloud/security-entrypoint.sh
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
