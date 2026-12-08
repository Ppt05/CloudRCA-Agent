# syntax=docker/dockerfile:1
# Next.js frontend. Build context is frontend/:
#   docker build -f deploy/docker/web.Dockerfile -t cloudrca-web frontend
# API_ORIGIN is the in-cluster API Service; Next.js writes the /api rewrite at build time,
# so it is a build argument (and also set at run time for the server).

ARG NODE_IMAGE=node:24-bookworm-slim

FROM ${NODE_IMAGE} AS build
ARG API_ORIGIN=http://cloudrca-api:8000
ENV NEXT_TELEMETRY_DISABLED=1 API_ORIGIN=${API_ORIGIN} PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY next.config.mjs next-env.d.ts tsconfig.json ./
COPY app ./app
RUN npm run build && npm prune --omit=dev --no-audit --no-fund

FROM ${NODE_IMAGE} AS web
ARG API_ORIGIN=http://cloudrca-api:8000
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 API_ORIGIN=${API_ORIGIN}
WORKDIR /web
COPY --from=build --chown=1000:1000 /web/package.json /web/next.config.mjs ./
COPY --from=build --chown=1000:1000 /web/node_modules ./node_modules
COPY --from=build --chown=1000:1000 /web/.next ./.next
USER 1000:1000
EXPOSE 3000
CMD ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
