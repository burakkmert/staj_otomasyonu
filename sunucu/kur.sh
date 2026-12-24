#!/usr/bin/env bash
# Taze bir Ubuntu 24.04 sunucuyu hazırlar (docs/canliya_alma.md, 6. adım):
#   1) sistem güncellemesi  2) 4 GB swap  3) Docker ve compose eklentisi  4) güvenlik duvarı (22, 80, 443)
#   5) ortak Docker ağı (ortak_ag)  6) ortak Caddy'nin başlatılması
#
# Kullanım (proje klasöründen):  sudo bash sunucu/kur.sh <sertifika-uyarilari-icin-eposta>
# E-posta yalnızca ilk çalıştırmada gerekir (sunucu/.env'ye yazılır). Betik tekrar çalıştırılabilir:
# yapılmış adımı yeniden yapmaz, bozmaz. Repoyu çekmez ve projenin .env dosyasını yazmaz.
set -euo pipefail

AG_ADI="ortak_ag"
SWAP_DOSYASI="/swapfile"
SWAP_BOYUTU="4G"

adim() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
tamam() { printf '\033[0;32m    %s\033[0m\n' "$*"; }
hata() { printf '\033[0;31mHATA: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || hata "sudo ile çalıştırın: sudo bash sunucu/kur.sh <eposta>"
# shellcheck disable=SC1091
. /etc/os-release
[ "${ID:-}" = "ubuntu" ] || hata "Bu betik Ubuntu içindir (bulunan: ${PRETTY_NAME:-bilinmiyor})."

SUNUCU_KLASORU="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KULLANICI="${SUDO_USER:-}"
ACME_EPOSTA="${1:-}"
export DEBIAN_FRONTEND=noninteractive
export NEEDRESTART_MODE=a      # Ubuntu 24.04: "hangi servis yeniden başlasın" sorusu çıkmasın

# --- 1) Sistem güncellemesi ----------------------------------------------------------------------
adim "1/6 Sistem güncelleniyor"
apt-get update -q
apt-get -y -q -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold" upgrade
apt-get -y -q install ca-certificates curl git ufw python3
timedatectl set-timezone Europe/Istanbul || true
tamam "Güncel. Saat dilimi: Europe/Istanbul"

# --- 2) 4 GB swap ----------------------------------------------------------------------------------
adim "2/6 Swap ($SWAP_BOYUTU)"
if grep -qx "$SWAP_DOSYASI" <<< "$(swapon --show=NAME --noheadings)"; then
  tamam "Swap zaten açık."
else
  if [ ! -f "$SWAP_DOSYASI" ]; then
    fallocate -l "$SWAP_BOYUTU" "$SWAP_DOSYASI" || dd if=/dev/zero of="$SWAP_DOSYASI" bs=1M count=4096 status=none
    chmod 600 "$SWAP_DOSYASI"
    mkswap "$SWAP_DOSYASI" >/dev/null
  fi
  swapon "$SWAP_DOSYASI"
  tamam "Swap açıldı."
fi
grep -q "^$SWAP_DOSYASI " /etc/fstab || echo "$SWAP_DOSYASI none swap sw 0 0" >> /etc/fstab
# Bellek dolmadıkça swap'a az başvur
echo "vm.swappiness=10" > /etc/sysctl.d/99-staj-swap.conf
sysctl -q -p /etc/sysctl.d/99-staj-swap.conf
free -h | sed 's/^/    /'

# --- 3) Docker ve compose eklentisi ----------------------------------------------------------------
adim "3/6 Docker"
if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  tamam "Docker zaten kurulu."
else
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -q
  apt-get -y -q install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
# Kapsayıcı günlükleri diski doldurmasın (her kapsayıcı en çok 3 x 10 MB)
if [ ! -f /etc/docker/daemon.json ]; then
  cat > /etc/docker/daemon.json <<'JSON'
{
  "log-driver": "json-file",
  "log-opts": { "max-size": "10m", "max-file": "3" }
}
JSON
  systemctl restart docker
fi
systemctl enable --now docker >/dev/null 2>&1
if [ -n "$KULLANICI" ] && ! grep -qw docker <<< "$(id -nG "$KULLANICI")"; then
  usermod -aG docker "$KULLANICI"
  tamam "$KULLANICI docker grubuna eklendi (SSH penceresini kapatıp yeniden açınca geçerli olur)."
fi
docker --version | sed 's/^/    /'
docker compose version | sed 's/^/    /'

# --- 4) Güvenlik duvarı ----------------------------------------------------------------------------
adim "4/6 Güvenlik duvarı (22, 80, 443)"
ufw allow 22/tcp >/dev/null      # önce SSH: bağlantı kopmasın
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw allow 443/udp >/dev/null     # HTTP/3
ufw --force enable >/dev/null
ufw status | sed 's/^/    /'
# Not: Docker'ın yayımladığı portlar ufw'yi aşar; bu yüzden projeler port yayımlamaz, yalnızca Caddy 80/443.

# --- 5) Ortak Docker ağı ---------------------------------------------------------------------------
adim "5/6 Ortak Docker ağı ($AG_ADI)"
if docker network inspect "$AG_ADI" >/dev/null 2>&1; then
  tamam "Ağ zaten var."
else
  docker network create "$AG_ADI" >/dev/null
  tamam "Ağ oluşturuldu."
fi

# --- 6) Ortak Caddy --------------------------------------------------------------------------------
adim "6/6 Ortak Caddy"
ENV_DOSYASI="$SUNUCU_KLASORU/.env"
if [ ! -f "$ENV_DOSYASI" ]; then
  [ -n "$ACME_EPOSTA" ] || hata "İlk çalıştırmada e-posta gerekli: sudo bash sunucu/kur.sh sizin@adresiniz"
  # Sabit dış IP: önce Google Cloud'un iç bilgi servisinden, olmazsa dışarıdan sorulur
  IP="$(curl -fs -m 5 -H 'Metadata-Flavor: Google' \
        http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip || true)"
  [ -n "$IP" ] || IP="$(curl -fs -m 5 https://api.ipify.org || true)"
  [ -n "$IP" ] || hata "Dış IP bulunamadı. sunucu/.env.ornek'i sunucu/.env adıyla kopyalayıp elle doldurun."
  printf 'SUNUCU_IP=%s\nACME_EPOSTA=%s\n' "$IP" "$ACME_EPOSTA" > "$ENV_DOSYASI"
  tamam "sunucu/.env yazıldı (SUNUCU_IP=$IP)."
else
  tamam "sunucu/.env zaten var, değiştirilmedi."
fi
[ -n "$KULLANICI" ] && chown "$KULLANICI": "$ENV_DOSYASI"
# shellcheck disable=SC1090
. "$ENV_DOSYASI"

docker compose -f "$SUNUCU_KLASORU/docker-compose.yml" run --rm --no-deps caddy \
  caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 \
  || hata "Caddyfile geçersiz: docker compose -f sunucu/docker-compose.yml run --rm caddy caddy validate --config /etc/caddy/Caddyfile"
docker compose -f "$SUNUCU_KLASORU/docker-compose.yml" up -d
tamam "Caddy çalışıyor."

cat <<SON

Sunucu hazır.
  Staj adresi:     https://staj.${SUNUCU_IP}.sslip.io   (proje başlatılınca açılır)
  Game jam adresi: https://gamejam.${SUNUCU_IP}.sslip.io (sunucu/Caddyfile'da açılınca)

$( [ -f /var/run/reboot-required ] && echo "Çekirdek güncellendi: uygun bir anda 'sudo reboot' (kapsayıcılar kendiliğinden açılır)." )
Sıradaki adım: SSH penceresini kapatıp yeniden açın (docker grubu için), sonra
docs/canliya_alma.md 7. adım (.env dosyası).
SON
