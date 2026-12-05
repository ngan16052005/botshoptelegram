#!/usr/bin/env bash
set -euo pipefail

# Process manager cho Docker-VPS khong co systemd (Nodaroo, Pterodactyl, NAT VPS...)
# Cach dung:
#   chmod +x deploy/run_nodaroo.sh
#   ./deploy/run_nodaroo.sh setup     # Cai python3-venv & dependencies lan dau
#   ./deploy/run_nodaroo.sh start     # Chay ngam co tu dong khoi dong lai
#   ./deploy/run_nodaroo.sh stop      # Dung bot
#   ./deploy/run_nodaroo.sh restart   # Khoi dong lai
#   ./deploy/run_nodaroo.sh status    # Kiem tra trang thai
#   ./deploy/run_nodaroo.sh logs      # Xem log truc tiep

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

PID_FILE="$APP_DIR/data/supervisor.pid"
CHILD_PID_FILE="$APP_DIR/data/bot.pid"
LOG_DIR="$APP_DIR/logs"
LOG_FILE="$LOG_DIR/bot.log"

mkdir -p "$APP_DIR/data" "$LOG_DIR"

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

is_running() {
  [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

cmd_start() {
  ensure_env
  if [[ ! -x "$APP_DIR/.venv/bin/python" ]]; then
    cmd_setup
  fi
  if is_running; then
    echo "Bot dang chay roi (Supervisor PID $(cat "$PID_FILE"))."
    exit 0
  fi

  # Chay vong lap supervisor ngam de tu restart neu crash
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
}

cmd_stop() {
  if [[ -f "$PID_FILE" ]]; then
    kill "$(cat "$PID_FILE")" 2>/dev/null || true
    rm -f "$PID_FILE"
  fi
  if [[ -f "$CHILD_PID_FILE" ]]; then
    kill "$(cat "$CHILD_PID_FILE")" 2>/dev/null || true
    rm -f "$CHILD_PID_FILE"
  fi
  echo "🛑 Da dung bot."
}

cmd_status() {
  if is_running; then
    echo "🟢 DANG CHAY (Supervisor PID: $(cat "$PID_FILE"), App PID: $(cat "$CHILD_PID_FILE" 2>/dev/null || echo '?'))"
    tail -n 10 "$LOG_FILE" 2>/dev/null || true
  else
    echo "🔴 DANG DUNG"
  fi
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
