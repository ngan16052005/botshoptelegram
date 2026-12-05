#!/usr/bin/env bash
set -euo pipefail

# Process manager cho Docker-VPS khong co systemd (Nodaroo, Pterodactyl, NAT VPS...)
# Tu dong chay ngam Bot + Web Admin va (tuy chon) Tunnel HTTPS co dinh (Cloudflare / ngrok).
# Cach dung:
#   chmod +x deploy/run_nodaroo.sh
#   ./deploy/run_nodaroo.sh setup     # Cai python3-venv & dependencies lan dau
#   ./deploy/run_nodaroo.sh start     # Chay ngam (co auto-restart + tunnel neu da cau hinh)
#   ./deploy/run_nodaroo.sh stop      # Dung bot & tunnel
#   ./deploy/run_nodaroo.sh restart   # Khoi dong lai
#   ./deploy/run_nodaroo.sh status    # Kiem tra trang thai
#   ./deploy/run_nodaroo.sh logs      # Xem log bot truc tiep

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

PID_FILE="$APP_DIR/data/supervisor.pid"
CHILD_PID_FILE="$APP_DIR/data/bot.pid"
TUNNEL_SUP_PID="$APP_DIR/data/tunnel_sup.pid"
TUNNEL_CHILD_PID="$APP_DIR/data/tunnel.pid"
LOG_DIR="$APP_DIR/logs"
LOG_FILE="$LOG_DIR/bot.log"
TUNNEL_LOG="$LOG_DIR/tunnel.log"

mkdir -p "$APP_DIR/data" "$LOG_DIR"

get_env_val() {
  local key="$1"
  if [[ ! -f "$APP_DIR/.env" ]]; then
    echo ""
    return 0
  fi
  (grep -E "^${key}=" "$APP_DIR/.env" || true) | tail -n 1 | cut -d'=' -f2- | tr -d '\r' | sed 's/^["'\'']//;s/["'\'']$//'
}

ensure_env() {
  if [[ ! -f "$APP_DIR/.env" ]]; then
    cp "$APP_DIR/.env.example" "$APP_DIR/.env"
    if command -v openssl >/dev/null 2>&1; then
      RAND_WEB="$(openssl rand -hex 32)"
      RAND_TG="$(openssl rand -hex 24)"
      sed -i "s|replace-with-a-random-64-char-hex-secret-key|${RAND_WEB}|g" "$APP_DIR/.env"
      sed -i "s|change-this-telegram-webhook-secret|${RAND_TG}|g" "$APP_DIR/.env"
    fi
    echo ">>> Da tao file .env! Hay dien BOT_TOKEN, ADMIN_IDS, ADMIN_WEB_PASSWORD vao .env roi chay lai."
    exit 1
  fi
}

cmd_setup() {
  echo "[1/3] Kiem tra Python 3..."
  if ! command -v python3 >/dev/null 2>&1; then
    apt-get update -y && apt-get install -y python3 python3-venv python3-pip curl git
  fi
  if ! python3 -m venv --help >/dev/null 2>&1; then
    apt-get update -y && apt-get install -y python3-venv python3-pip
  fi

  echo "[2/3] Tao moi truong ao .venv & cai thu vien..."
  python3 -m venv "$APP_DIR/.venv"
  "$APP_DIR/.venv/bin/pip" install --upgrade pip
  "$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

  echo "[3/3] Xong! Chay './deploy/run_nodaroo.sh start' de khoi dong bot."
}

is_pid_alive() {
  local pfile="$1"
  [[ -f "$pfile" ]] && kill -0 "$(cat "$pfile")" 2>/dev/null
}

start_tunnel_if_configured() {
  local cf_token ngrok_token ngrok_domain app_port arch
  cf_token="$(get_env_val CLOUDFLARE_TUNNEL_TOKEN)"
  ngrok_token="$(get_env_val NGROK_AUTHTOKEN)"
  ngrok_domain="$(get_env_val NGROK_DOMAIN)"
  app_port="$(get_env_val APP_PORT)"
  app_port="${app_port:-8080}"
  arch="$(uname -m)"

  if is_pid_alive "$TUNNEL_SUP_PID"; then
    return
  fi

  if [[ -n "$cf_token" ]]; then
    if ! command -v cloudflared >/dev/null 2>&1; then
      local cf_arch="amd64"
      [[ "$arch" == "aarch64" || "$arch" == "arm64" ]] && cf_arch="arm64"
      echo ">>> Dang tai cloudflared (${cf_arch})..."
      curl -fsSL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${cf_arch}" -o /usr/local/bin/cloudflared
      chmod +x /usr/local/bin/cloudflared
    fi
    nohup bash -c '
      while true; do
        echo "=== [$(date -Iseconds)] Starting Cloudflare Tunnel ===" >> "'"$TUNNEL_LOG"'"
        cloudflared tunnel --no-autoupdate run --token "'"$cf_token"'" >> "'"$TUNNEL_LOG"'" 2>&1 &
        CPID=$!
        echo "$CPID" > "'"$TUNNEL_CHILD_PID"'"
        wait "$CPID" || true
        sleep 5
      done
    ' >/dev/null 2>&1 &
    echo $! > "$TUNNEL_SUP_PID"
    echo "🌐 Cloudflare Named Tunnel da bat ngam (log: logs/tunnel.log)"
    return
  fi

  if [[ -n "$ngrok_token" && -n "$ngrok_domain" ]]; then
    ngrok_domain="${ngrok_domain#https://}"
    ngrok_domain="${ngrok_domain#http://}"
    ngrok_domain="${ngrok_domain%/}"
    if ! command -v ngrok >/dev/null 2>&1; then
      local ng_arch="amd64"
      [[ "$arch" == "aarch64" || "$arch" == "arm64" ]] && ng_arch="arm64"
      echo ">>> Dang tai ngrok (${ng_arch})..."
      curl -fsSL "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-${ng_arch}.tgz" -o /tmp/ngrok.tgz
      tar -xzf /tmp/ngrok.tgz -C /usr/local/bin ngrok
      chmod +x /usr/local/bin/ngrok
      rm -f /tmp/ngrok.tgz
    fi
    ngrok config add-authtoken "$ngrok_token" >/dev/null 2>&1 || true
    nohup bash -c '
      while true; do
        echo "=== [$(date -Iseconds)] Starting ngrok static domain ===" >> "'"$TUNNEL_LOG"'"
        ngrok http "'"$app_port"'" --url="https://'"$ngrok_domain"'" --log=stdout >> "'"$TUNNEL_LOG"'" 2>&1 &
        CPID=$!
        echo "$CPID" > "'"$TUNNEL_CHILD_PID"'"
        wait "$CPID" || true
        sleep 5
      done
    ' >/dev/null 2>&1 &
    echo $! > "$TUNNEL_SUP_PID"
    echo "🌐 ngrok Tunnel da bat ngam -> https://${ngrok_domain}/admin"
  fi
}

cmd_start() {
  ensure_env
  if [[ ! -x "$APP_DIR/.venv/bin/python" ]]; then
    cmd_setup
  fi
  if is_pid_alive "$PID_FILE"; then
    echo "Bot dang chay roi (Supervisor PID $(cat "$PID_FILE"))."
  else
    nohup bash -c '
      cd "'"$APP_DIR"'"
      while true; do
        echo "=== [$(date -Iseconds)] Starting Bot + Web Admin ===" >> "'"$LOG_FILE"'"
        "'"$APP_DIR"'/.venv/bin/python" -m app.main >> "'"$LOG_FILE"'" 2>&1 &
        CHILD_PID=$!
        echo "$CHILD_PID" > "'"$CHILD_PID_FILE"'"
        wait "$CHILD_PID" || true
        echo "=== [$(date -Iseconds)] Process exited, restarting in 5s... ===" >> "'"$LOG_FILE"'"
        sleep 5
      done
    ' >/dev/null 2>&1 &
    echo $! > "$PID_FILE"
    sleep 2
    echo "✅ Bot da chay ngam! Xem log: ./deploy/run_nodaroo.sh logs"
  fi
  start_tunnel_if_configured
}

cmd_stop() {
  for f in "$PID_FILE" "$CHILD_PID_FILE" "$TUNNEL_SUP_PID" "$TUNNEL_CHILD_PID"; do
    if [[ -f "$f" ]]; then
      kill "$(cat "$f")" 2>/dev/null || true
      rm -f "$f"
    fi
  done
  echo "🛑 Da dung bot va tunnel."
}

cmd_status() {
  if is_pid_alive "$PID_FILE"; then
    echo "🟢 BOT: DANG CHAY (Supervisor PID: $(cat "$PID_FILE"), App PID: $(cat "$CHILD_PID_FILE" 2>/dev/null || echo '?'))"
  else
    echo "🔴 BOT: DANG DUNG"
  fi
  if is_pid_alive "$TUNNEL_SUP_PID"; then
    echo "🟢 TUNNEL: DANG CHAY (PID: $(cat "$TUNNEL_CHILD_PID" 2>/dev/null || echo '?'))"
  else
    echo "⚪ TUNNEL: CHUA BAT"
  fi
  tail -n 8 "$LOG_FILE" 2>/dev/null || true
}

cmd_logs() {
  touch "$LOG_FILE"
  tail -n 50 -f "$LOG_FILE"
}

case "${1:-}" in
  setup)   cmd_setup ;;
  start)   cmd_start ;;
  stop)    cmd_stop ;;
  restart) cmd_stop; sleep 1; cmd_start ;;
  status)  cmd_status ;;
  logs)    cmd_logs ;;
  *)
    echo "Cach dung: $0 {setup|start|stop|restart|status|logs}"
    exit 1
    ;;
esac
