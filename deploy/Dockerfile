FROM node:24-alpine AS ui
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund --ignore-scripts
COPY API-CONTRACT.json ../
COPY frontend/*.ts frontend/*.tsx frontend/*.css frontend/index.html frontend/tsconfig.json ./
COPY frontend/admin/student.pdf ./admin/
COPY frontend/pulse-icon.svg ./
COPY frontend/public/guide/ ./public/guide/
ARG PUBLIC_ORIGIN
RUN test -n "$PUBLIC_ORIGIN" && VITE_API_BASE_URL="$PUBLIC_ORIGIN" npm run build

FROM caddy:2-alpine
COPY --from=ui /app/frontend/dist /srv
COPY deploy/Caddyfile /etc/caddy/Caddyfile
