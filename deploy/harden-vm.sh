#!/usr/bin/env bash
# Безопасный харденинг Linux-виртуалки (Ubuntu/Debian) перед живой презентацией.
# Запуск на VM: sudo bash deploy/harden-vm.sh
# Опционально (ТОЛЬКО если вы уверены, что вход по SSH-ключу работает):
#   sudo bash deploy/harden-vm.sh --disable-passwords

set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Запустите скрипт от root: sudo bash deploy/harden-vm.sh" >&2
  exit 1
fi

DISABLE_PASSWORDS=false
if [[ "${1:-}" == "--disable-passwords" ]]; then
  DISABLE_PASSWORDS=true
fi

echo "=== 1. Аудит текущих открытых портов ==="
ss -tulnp || true

# Определяем текущий рабочий SSH-порт, чтобы гарантированно не потерять доступ
SSH_PORT="$(sshd -T 2>/dev/null | awk '/^port / {print $2; exit}')"
SSH_PORT="${SSH_PORT:-22}"
echo "Обнаружен рабочий порт SSH: ${SSH_PORT}"
if [[ -n "${SSH_CONNECTION:-}" ]]; then
  echo "Текущая SSH-сессия: ${SSH_CONNECTION}"
fi

echo "=== 2. Проверка, что бэкенд (8765) не слушает публичный 0.0.0.0 ==="
if ss -tuln | grep -E '0\.0\.0\.0:8765|\*:8765|\[::\]:8765' >/dev/null 2>&1; then
  echo "ВНИМАНИЕ: порт 8765 слушает 0.0.0.0! В compose.yaml должен быть 127.0.0.1:8765:8765." >&2
else
  echo "OK: порт 8765 не открыт наружу."
fi

echo "=== 3. Настройка UFW (наружу только SSH:${SSH_PORT}, 80/tcp, 443/tcp, 443/udp) ==="
if ! command -v ufw >/dev/null 2>&1; then
  apt-get update -qq && apt-get install -y -qq ufw
fi
ufw default deny incoming
ufw default allow outgoing
# Ограничение частоты новых подключений к SSH (защита от брутфорса, не рвёт активную сессию)
ufw limit "${SSH_PORT}/tcp" comment "SSH rate-limited"
ufw allow 80/tcp comment "HTTP (Caddy ACME/redirect)"
ufw allow 443/tcp comment "HTTPS (Caddy)"
ufw allow 443/udp comment "HTTP/3 QUIC (Caddy)"
ufw --force enable
ufw status verbose

echo "=== 4. Установка и настройка fail2ban для SSH ==="
if ! command -v fail2ban-client >/dev/null 2>&1; then
  apt-get update -qq && apt-get install -y -qq fail2ban
fi
cat >/etc/fail2ban/jail.d/w-corrosive-ssh.local <<EOF
[sshd]
enabled = true
port = ${SSH_PORT}
maxretry = 5
findtime = 10m
bantime = 1h
EOF
systemctl enable --now fail2ban
systemctl restart fail2ban
fail2ban-client status sshd || true

echo "=== 5. Безопасный харденинг sshd (с проверкой sshd -t) ==="
HARDEN_CONF="/etc/ssh/sshd_config.d/99-w-corrosive-hardening.conf"
{
  echo "PermitEmptyPasswords no"
  echo "MaxAuthTries 3"
  echo "LoginGraceTime 30"
  echo "X11Forwarding no"
  echo "PermitRootLogin prohibit-password"
  if [[ "${DISABLE_PASSWORDS}" == "true" ]]; then
    TARGET_USER="${SUDO_USER:-root}"
    KEY_FILE="$(eval echo "~${TARGET_USER}")/.ssh/authorized_keys"
    if [[ -s "${KEY_FILE}" ]]; then
      echo "PasswordAuthentication no"
      echo "KbdInteractiveAuthentication no"
      echo "PubkeyAuthentication yes"
    else
      echo "# Пропущено отключение паролей: ${KEY_FILE} не найден или пуст!" >&2
    fi
  fi
} >"${HARDEN_CONF}"

if sshd -t; then
  systemctl reload ssh || systemctl reload sshd
  echo "OK: sshd обновлён и перезагружен без разрыва сессии."
else
  echo "ОШИБКА проверки sshd -t — откатываю ${HARDEN_CONF}!" >&2
  rm -f "${HARDEN_CONF}"
  exit 1
fi

echo "=== 6. Защита сетевого стека ядра (SYN-flood / spoof protection) ==="
cat >/etc/sysctl.d/99-w-corrosive-net.conf <<'EOF'
net.ipv4.tcp_syncookies = 1
net.ipv4.conf.all.rp_filter = 1
net.ipv4.conf.default.rp_filter = 1
net.ipv4.tcp_max_syn_backlog = 2048
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv4.icmp_echo_ignore_broadcasts = 1
EOF
sysctl --system >/dev/null

echo "=== ГОТОВО: виртуалка защищена ==="
echo "Итоговые слушающие порты:"
ss -tulnp | grep -E 'LISTEN|UNCONN' || true
