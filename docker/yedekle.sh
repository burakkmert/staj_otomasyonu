#!/bin/sh
# Günlük yedek: veritabanı dökümü ve yüklenen belgeler (veri/). docs/kurulum.md, "Yedekleme".
# Proje klasöründen çalıştırılır:  sh docker/yedekle.sh ~/yedek/staj   (ya da ./sunucu/staj.sh yedek)
# Şifreleme anahtarı (STAJ_SIFRELEME_ANAHTARI) bu yedeğe KONMAZ; ayrı ve güvenli bir yerde saklanır.
set -eu
HEDEF="${1:-$HOME/yedek/staj}"
SAKLA_GUN="${SAKLA_GUN:-14}"
ZAMAN="$(date +%Y-%m-%d_%H%M)"
mkdir -p "$HEDEF"
umask 077

docker compose -f docker-compose.prod.yml --env-file "${STAJ_ENV_DOSYASI:-.env}" exec -T db pg_dump -U staj -d staj --format=custom \
  > "$HEDEF/veritabani_$ZAMAN.dump"
# Arşivde klasör "veri/" adıyla durur; geri yükleme proje klasörüne açar
VERI="${VERI_YOLU:-veri}"
tar -czf "$HEDEF/veri_$ZAMAN.tar.gz" -C "$(dirname "$VERI")" "$(basename "$VERI")"

# Eski yedekleri sil
find "$HEDEF" -name 'veritabani_*.dump' -mtime +"$SAKLA_GUN" -delete
find "$HEDEF" -name 'veri_*.tar.gz' -mtime +"$SAKLA_GUN" -delete
echo "Yedek alındı: $HEDEF ($ZAMAN)"
