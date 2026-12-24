#!/bin/sh
# Günlük yedek: veritabanı dökümü ve yüklenen belgeler (veri/). docs/kurulum.md, "Yedekleme".
# Proje klasöründen çalıştırılır:  sh docker/yedekle.sh /yedek/staj
# Şifreleme anahtarı (STAJ_SIFRELEME_ANAHTARI) bu yedeğe KONMAZ; ayrı ve güvenli bir yerde saklanır.
set -eu
HEDEF="${1:-/yedek/staj}"
SAKLA_GUN="${SAKLA_GUN:-14}"
ZAMAN="$(date +%Y-%m-%d_%H%M)"
mkdir -p "$HEDEF"
umask 077

docker compose -f docker-compose.prod.yml exec -T db pg_dump -U staj -d staj --format=custom \
  > "$HEDEF/veritabani_$ZAMAN.dump"
tar -czf "$HEDEF/veri_$ZAMAN.tar.gz" veri

# Eski yedekleri sil
find "$HEDEF" -name 'veritabani_*.dump' -mtime +"$SAKLA_GUN" -delete
find "$HEDEF" -name 'veri_*.tar.gz' -mtime +"$SAKLA_GUN" -delete
echo "Yedek alındı: $HEDEF ($ZAMAN)"
