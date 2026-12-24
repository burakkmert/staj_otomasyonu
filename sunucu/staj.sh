#!/usr/bin/env bash
# Sunucuda staj projesinin kısa komutları (docs/canliya_alma.md). Proje klasörünün içinden ya da dışından:
#   ./sunucu/staj.sh <komut> [değerler]
# Komutların listesi için: ./sunucu/staj.sh yardim
set -euo pipefail

PROJE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJE"
# Ayar dosyası: .env (prova için başka bir dosya: STAJ_ENV_DOSYASI=yol/prova.env ./sunucu/staj.sh ...)
ENV_DOSYASI="${STAJ_ENV_DOSYASI:-.env}"
export STAJ_ENV_DOSYASI="$ENV_DOSYASI"
DC=(docker compose -f docker-compose.prod.yml --env-file "$ENV_DOSYASI")
CADDY=(docker compose -f sunucu/docker-compose.yml)
YEDEK_KLASORU="${YEDEK_KLASORU:-$HOME/yedek/staj}"

hata() { printf '\033[0;31mHATA: %s\033[0m\n' "$*" >&2; exit 1; }
baslik() { printf '\n\033[1;34m== %s\033[0m\n' "$*"; }

env_degeri() {   # .env'deki bir değeri okur (yalnızca gizli olmayanlar için kullanılır)
  grep -E "^$1=" "$ENV_DOSYASI" 2>/dev/null | tail -n1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'
}

env_var_mi() { [ -f "$ENV_DOSYASI" ] || hata "$ENV_DOSYASI yok. docs/canliya_alma.md 7. adım: cp .env.uretim.ornek .env"; }

yardim() {
  cat <<'YARDIM'
Kullanım: ./sunucu/staj.sh <komut>

  baslat                      Derler ve başlatır (ilk kurulum ve .env değişince)
  durdur                      Kapatır (veriler silinmez)
  durum                       Kapsayıcıların durumu
  gunluk [backend|web|db]     Günlükleri izler (çıkmak için Ctrl+C); varsayılan backend
  saglik                      Sağlık kontrolü: kapsayıcılar, API, ayar denetimi, dış HTTPS adresi
  denetle                     Yalnızca .env ayar denetimi (unutulan değerler)
  baskan <eposta> "<Ad Soyad>" [kişisel_eposta]        Komisyon başkanı hesabı açar
  hesap <rol> <eposta> "<Ad Soyad>" [kişisel_eposta]   Personel hesabı açar; rol: baskan, uye, danisman, buro
                              (eposta okul dışı da olabilir; kişisel e-posta yazılırsa iki adresle de girer)
  personel-eposta <eposta> <kişisel|->  Personelin kişisel e-postasını ekler/değiştirir; "-" siler
  eposta-dene [--goster] [--yanitsiz] <adres>  Deneme e-postası; --goster başlıklar, --yanitsiz Reply-To'suz
  kod-uret <eposta>                    Acil durum: 30 dakikalık tek kullanımlık giriş kodu (e-posta gitmez)
  guncelle                    git pull + yeniden derleme + sağlık kontrolü
  yedek [klasör]              Veritabanı ve belgelerin yedeği (varsayılan ~/yedek/staj)
  geri-yukle <dump> [veri.tar.gz]       Yedekten geri yükler (önce onay ister)
  anahtar-uret                .env için JWT, veritabanı ve şifreleme anahtarı üretir
  push-anahtari               Web push (VAPID) anahtar çifti üretir
  caddy-yenile                sunucu/Caddyfile değişince ortak Caddy'yi yeniden yükler
  caddy-gunluk                Ortak Caddy'nin günlükleri (sertifika sorunları burada)
YARDIM
}

saglik() {
  env_var_mi
  local sorun=0
  baslik "Kapsayıcılar"
  "${DC[@]}" ps --format 'table {{.Service}}\t{{.Status}}'
  "${CADDY[@]}" ps --format 'table {{.Service}}\t{{.Status}}' 2>/dev/null || echo "Ortak Caddy çalışmıyor!"

  baslik "API (kapsayıcının içinden)"
  if "${DC[@]}" exec -T backend python -c \
      "import json,urllib.request; print(json.load(urllib.request.urlopen('http://localhost:8000/api/saglik', timeout=5)))"; then
    :
  else
    echo "API cevap vermedi. Günlük: ./sunucu/staj.sh gunluk"; sorun=1
  fi

  baslik "Ayar denetimi"
  "${DC[@]}" exec -T backend python -m app.uretim_denetimi || sorun=1

  baslik "Dış adres (HTTPS)"
  local site; site="$(env_degeri SITE_ADRESI)"
  if [ -n "$site" ]; then
    if curl -fsS -m 15 -o /dev/null -w "%{http_code} $site/api/saglik\n" "$site/api/saglik"; then
      :
    else
      echo "Dış adrese ulaşılamadı: $site (Caddy günlüğü: ./sunucu/staj.sh caddy-gunluk)"; sorun=1
    fi
  else
    echo "SITE_ADRESI .env'de yok."; sorun=1
  fi

  baslik "Bellek ve disk"
  free -h 2>/dev/null | head -n 3 || true
  df -h / 2>/dev/null | tail -n 1 || true
  echo
  if [ "$sorun" -eq 0 ]; then echo "SONUÇ: her şey yolunda."; else echo "SONUÇ: yukarıdaki sorunlara bakın."; fi
  return "$sorun"
}

geri_yukle() {
  local dump="${1:-}" veri="${2:-}"
  [ -f "$dump" ] || hata "Döküm dosyası bulunamadı: $dump (ör. ~/yedek/staj/veritabani_2027-06-01_0315.dump)"
  [ -z "$veri" ] || [ -f "$veri" ] || hata "Belge arşivi bulunamadı: $veri"
  echo "DİKKAT: Şu anki veritabanı${veri:+ ve veri/ klasörü} bu yedekle DEĞİŞTİRİLECEK."
  read -r -p "Devam etmek için EVET yazın: " cevap
  [ "$cevap" = "EVET" ] || { echo "Vazgeçildi."; exit 1; }
  # Geri yüklemeden önce şu anki durumun yedeği (geri dönülebilsin)
  sh docker/yedekle.sh "$YEDEK_KLASORU/geri_yukleme_oncesi"
  "${DC[@]}" stop backend
  "${DC[@]}" exec -T db pg_restore -U staj -d staj --clean --if-exists --no-owner < "$dump"
  if [ -n "$veri" ]; then
    local eski; eski="veri.eski_$(date +%Y-%m-%d_%H%M)"
    mv veri "$eski"
    tar -xzf "$veri" -C "$PROJE"
    echo "Eski belgeler $eski/ klasöründe; her şey yolundaysa silebilirsiniz (sudo rm -rf $eski)."
  fi
  "${DC[@]}" up -d backend
  echo "Geri yüklendi. Kontrol: ./sunucu/staj.sh saglik"
}

komut="${1:-yardim}"
shift || true
case "$komut" in
  baslat)
    env_var_mi
    "${DC[@]}" up -d --build
    echo "Başladı. İlk açılış 1-2 dakika sürer; kontrol: ./sunucu/staj.sh saglik" ;;
  durdur) "${DC[@]}" down ;;
  durum) "${DC[@]}" ps; "${CADDY[@]}" ps ;;
  gunluk) "${DC[@]}" logs -f --tail=200 "${1:-backend}" ;;
  saglik) saglik ;;
  denetle) "${DC[@]}" exec -T backend python -m app.uretim_denetimi ;;
  baskan)
    [ $# -ge 1 ] && [ $# -le 3 ] || hata 'Kullanım: ./sunucu/staj.sh baskan ad.soyad@balikesir.edu.tr "Ad Soyad" [kisisel@gmail.com]'
    "${DC[@]}" exec -T backend python -m app.hesap_ekle baskan "$@" ;;
  hesap)
    [ $# -ge 2 ] && [ $# -le 4 ] || hata 'Kullanım: ./sunucu/staj.sh hesap uye ad.soyad@balikesir.edu.tr "Ad Soyad" [kisisel@gmail.com]'
    "${DC[@]}" exec -T backend python -m app.hesap_ekle "$@" ;;
  personel-eposta)
    [ $# -eq 2 ] || hata 'Kullanım: ./sunucu/staj.sh personel-eposta ad.soyad@balikesir.edu.tr kisisel@gmail.com  (silmek için: -)'
    "${DC[@]}" exec -T backend python -m app.personel_eposta "$1" "$2" ;;
  kod-uret)
    [ $# -eq 1 ] || hata "Kullanım: ./sunucu/staj.sh kod-uret ad.soyad@balikesir.edu.tr"
    "${DC[@]}" exec -T backend python -m app.kod_uret "$1" ;;
  eposta-dene)
    [ $# -ge 1 ] || hata "Kullanım: ./sunucu/staj.sh eposta-dene [--goster] [--yanitsiz] adres@ornek.com"
    "${DC[@]}" exec -T backend python -m app.eposta_deneme "$@" ;;
  guncelle)
    git pull --ff-only
    "${DC[@]}" up -d --build
    docker image prune -f >/dev/null
    echo "Arka ucun açılması bekleniyor..."
    for _ in $(seq 1 24); do
      grep -q healthy <<< "$("${DC[@]}" ps backend --format '{{.Status}}')" && break
      sleep 5
    done
    saglik ;;
  yedek) sh docker/yedekle.sh "${1:-$YEDEK_KLASORU}" ;;
  geri-yukle) geri_yukle "$@" ;;
  anahtar-uret)
    python3 - <<'PY'
import base64, os, secrets
print("# Aşağıdaki satırları .env'deki aynı adlı satırların yerine yazın. Kimseyle paylaşmayın.")
print(f"POSTGRES_PASSWORD={secrets.token_urlsafe(32)}")
print(f"JWT_GIZLI_ANAHTAR={secrets.token_urlsafe(48)}")
print(f"STAJ_SIFRELEME_ANAHTARI={base64.urlsafe_b64encode(os.urandom(32)).decode()}")
print("# STAJ_SIFRELEME_ANAHTARI'nın bir kopyasını sunucunun DIŞINDA saklayın (docs/canliya_alma.md 12. bölüm).")
PY
    ;;
  push-anahtari)
    "${DC[@]}" build backend >/dev/null
    # Yalnızca anahtar üretir: veritabanına bağlanmaz, ağa çıkmaz (JWT değeri yalnızca içe aktarma için)
    docker run --rm --network none -e JWT_GIZLI_ANAHTAR=yalnizca-anahtar-uretimi staj-backend python -m app.bildirim.push ;;
  caddy-yenile)
    # Doğrulama yeni bir kapsayıcıda (dosyanın son hali); sonra Caddy yeniden açılır (1-2 saniye)
    "${CADDY[@]}" run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
    "${CADDY[@]}" up -d --force-recreate
    echo "Caddy yeniden açıldı. Sertifika durumu: ./sunucu/staj.sh caddy-gunluk" ;;
  caddy-gunluk) "${CADDY[@]}" logs -f --tail=200 caddy ;;
  yardim|-h|--help) yardim ;;
  *) yardim; exit 2 ;;
esac
