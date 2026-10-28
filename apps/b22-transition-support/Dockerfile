FROM node:22-bookworm-slim

ENV NODE_ENV=production \
    B22_ENV=production \
    B22_ENABLE_MOCK_AUTH=false \
    B22_STORAGE_TYPE=none \
    B22_HOST=0.0.0.0

WORKDIR /app
RUN chown node:node /app
COPY --chown=node:node package.json package-lock.json ./
USER node
RUN npm ci --omit=dev
COPY --chown=node:node src ./src
COPY --chown=node:node public ./public

EXPOSE 8080
CMD ["node", "src/server.js"]
