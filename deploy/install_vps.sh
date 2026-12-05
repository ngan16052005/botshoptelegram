#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Ubuntu / Debian VPS Quick Installer (Docker + Auto-HTTPS Caddy)
# Usage: chmod +x deploy/install_vps.sh && sudo ./deploy/install_vps.sh
# ==============================================================================

if [[ $EUID -ne 0 ]]; then
  echo "Vui long chay script voi quyen root (sudo ./deploy/install_vps.sh)"
  exit 1
fi

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

echo "[1/4] Cai dat Docker & Docker Compose (neu chua co)..."
if ! command -v docker >/dev/null 2>&1; then
  apt-get update -y
  apt-get install -y ca-certificates curl gnupg ufw openssl
  curl -fsSL https://get.docker.com | sh
  systemctl enable --now docker
fi

echo "[2/4] Khoi tao file .env..."
if [[ ! -f .env ]]; then
  cp .env.example .env
  RAND_WEB_KEY="$(openssl rand -hex 32)"
  RAND_TG_SECRET="$(openssl rand -hex 24)"
  sed -i "s|replace-with-a-random-64-char-hex-secret-key|${RAND_WEB_KEY}|g" .env
  sed -i "s|change-this-telegram-webhook-secret|${RAND_TG_SECRET}|g" .env
  echo ">>> Da tao .env voi secret key ngau nhien."
  echo ">>> Hay dien BOT_TOKEN, ADMIN_IDS, ADMIN_WEB_PASSWORD, BANK_* vao .env truoc khi chay!"
fi

echo "[3/4] Cau hinh Firewall (UFW: SSH 22, HTTP 80, HTTPS 443)..."
if command -v ufw >/dev/null 2>&1; then
  ufw allow 22/tcp || true
  ufw allow 80/tcp || true
  ufw allow 443/tcp || true
fi

mkdir -p data

echo "[4/4] Huong dan khoi chay:"
echo "  1. Sua file cau hinh: nano ${APP_DIR}/.env"
echo "  2. Chay khong can domain (chi dung Polling + Web local):"
echo "     docker compose up -d --build"
echo "  3. Chay kem Domain + HTTPS tu dong (khuyen dung cho Webhook SePay/PayOS/Casso):"
echo "     Them DOMAIN=shop.yourdomain.com va WEB_COOKIE_SECURE=true vao .env, roi chay:"
echo "     docker compose --profile https up -d --build"
echo "  4. Xem log: docker compose logs -f bot"
