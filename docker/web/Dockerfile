# Ön yüzün üretim derlemesi: Vite çıktısı küçük bir Caddy ile sunulur (yalnızca dosyalar; /api'yi
# sunucudaki ortak Caddy doğrudan arka uca yönlendirir).
FROM node:24-alpine AS derleme
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY --from=derleme /app/dist /srv
COPY Caddyfile.web /etc/caddy/Caddyfile
