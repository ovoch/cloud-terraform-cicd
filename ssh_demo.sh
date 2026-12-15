#!/usr/bin/env bash
# =============================================================================
# SSH demo: генерация ключей, вход по ключу, TOFU (known_hosts), отзыв доступа.
#   1. Ключи ed25519 и ecdsa (256 бит): публичный ключ, отпечатки SHA-256, размеры.
#   2. Временный SSH-сервер: контейнер alpine:3.20 + openssh на порту 2222
#      (PasswordAuthentication=no, PubkeyAuthentication=yes).
#   3. Вход по ключу ed25519, выполнение команды, вывод known_hosts (TOFU).
#   4. Отзыв ключа (очистка authorized_keys) -> повторный вход отклоняется.
#   5. Уборка контейнера и временных файлов через trap cleanup EXIT.
# =============================================================================
set -euo pipefail

CONTAINER_NAME="lab5-ssh-demo"
SSH_PORT=2222
SSH_HOST="127.0.0.1"
WORKDIR="$(mktemp -d -t ssh_demo.XXXXXX)"
KNOWN_HOSTS="${WORKDIR}/known_hosts"

cleanup() {
  local rc=$?
  echo ""
  echo "=== Cleanup ==="
  docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
  rm -rf "${WORKDIR}"
  echo "Container '${CONTAINER_NAME}' and temp dir '${WORKDIR}' removed"
  exit "${rc}"
}
trap cleanup EXIT

section() {
  echo ""
  echo "=== $* ==="
}

ssh_opts=(
  -i "${WORKDIR}/id_ed25519"
  -p "${SSH_PORT}"
  -o IdentitiesOnly=yes
  -o BatchMode=yes
  -o PreferredAuthentications=publickey
  -o PasswordAuthentication=no
  -o StrictHostKeyChecking=accept-new
  -o UserKnownHostsFile="${KNOWN_HOSTS}"
  -o HashKnownHosts=no
  -o ConnectTimeout=5
  -o LogLevel=ERROR
)

# --- 1. Генерация ключей -----------------------------------------------------
section "1. Key generation (ed25519, ecdsa-256)"
ssh-keygen -q -t ed25519 -N "" -C "lab5-ed25519" -f "${WORKDIR}/id_ed25519"
ssh-keygen -q -t ecdsa -b 256 -N "" -C "lab5-ecdsa" -f "${WORKDIR}/id_ecdsa"

for key in id_ed25519 id_ecdsa; do
  echo ""
  echo "--- ${key} ---"
  echo "Public key:"
  cat "${WORKDIR}/${key}.pub"
  echo "Fingerprint (SHA-256):"
  ssh-keygen -l -E sha256 -f "${WORKDIR}/${key}.pub"
  echo "File sizes:"
  echo "  private ${key}:     $(stat -c %s "${WORKDIR}/${key}") bytes"
  echo "  public  ${key}.pub: $(stat -c %s "${WORKDIR}/${key}.pub") bytes"
done

# --- 2. Временный SSH-сервер ------------------------------------------------
section "2. Start temporary SSH server (alpine:3.20 + openssh, port ${SSH_PORT})"
docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
docker run -d --name "${CONTAINER_NAME}" -p "${SSH_PORT}:22" alpine:3.20 sh -c '
  set -e
  apk add --no-cache -q openssh
  ssh-keygen -A
  mkdir -p /root/.ssh && chmod 700 /root/.ssh
  touch /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys
  exec /usr/sbin/sshd -D -e \
    -o PasswordAuthentication=no \
    -o KbdInteractiveAuthentication=no \
    -o PubkeyAuthentication=yes \
    -o PermitRootLogin=prohibit-password
' >/dev/null

echo -n "Waiting for sshd"
for _ in $(seq 1 60); do
  if ssh-keyscan -p "${SSH_PORT}" -T 2 "${SSH_HOST}" 2>/dev/null | grep -q ssh-ed25519; then
    echo " ready"
    break
  fi
  echo -n "."
  sleep 1
done
ssh-keyscan -p "${SSH_PORT}" -T 2 "${SSH_HOST}" 2>/dev/null | grep -q ssh-ed25519 \
  || { echo " sshd did not start"; docker logs "${CONTAINER_NAME}"; exit 1; }

echo "sshd effective auth settings:"
docker exec "${CONTAINER_NAME}" sh -c \
  "/usr/sbin/sshd -T -o PasswordAuthentication=no -o PubkeyAuthentication=yes | grep -Ei '^(passwordauthentication|pubkeyauthentication) '"

echo "Adding ed25519 public key to /root/.ssh/authorized_keys"
docker exec -i "${CONTAINER_NAME}" sh -c 'cat >> /root/.ssh/authorized_keys' < "${WORKDIR}/id_ed25519.pub"

# --- 3. Вход по ключу + TOFU ------------------------------------------------
section "3. Key-based login + known_hosts (TOFU)"
ssh "${ssh_opts[@]}" "root@${SSH_HOST}" \
  'echo "Hello from $(hostname) as $(whoami)"; uname -sr; cat /etc/alpine-release'
echo "SSH login with ed25519 key: OK"

echo ""
echo "known_hosts (host key remembered on first connect - Trust On First Use):"
cat "${KNOWN_HOSTS}"
echo "Host key fingerprint (SHA-256):"
ssh-keygen -l -E sha256 -f "${KNOWN_HOSTS}"

# --- 4. Отзыв доступа ---------------------------------------------------------
section "4. Revoke access (clear authorized_keys)"
docker exec "${CONTAINER_NAME}" sh -c ': > /root/.ssh/authorized_keys'
echo "authorized_keys size: $(docker exec "${CONTAINER_NAME}" stat -c %s /root/.ssh/authorized_keys) bytes"

if ssh "${ssh_opts[@]}" "root@${SSH_HOST}" 'echo should-not-happen' 2>/dev/null; then
  echo "ERROR: login still possible after key revocation!"
  exit 1
fi
echo "Repeated login rejected (Permission denied (publickey)): OK"

section "SSH demo PASSED"
