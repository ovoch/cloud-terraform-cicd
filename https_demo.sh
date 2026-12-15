#!/usr/bin/env bash
# HTTPS-демо для проекта: свой CA -> сертификат сервера -> приложение по TLS -> проверка curl/openssl.
set -euo pipefail
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*"   # Git Bash на Windows: не превращать "/O=..." в путь
cd "$(dirname "$0")"
mkdir -p certs && cd certs

echo "=== 1. Root CA + сертификат сервера (SAN: localhost, 127.0.0.1) ==="
openssl ecparam -name prime256v1 -genkey -noout -out ca.key
openssl req -x509 -new -key ca.key -sha256 -days 365 -subj "/O=Lab5 Demo/CN=Lab5 Root CA" \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" -out ca.crt
openssl ecparam -name prime256v1 -genkey -noout -out server.key
openssl req -new -key server.key -subj "/O=Lab5 Demo/CN=localhost" -out server.csr
printf "basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n" > server.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 90 -sha256 -extfile server.ext -out server.crt
openssl verify -CAfile ca.crt server.crt
chmod 644 server.key ca.key   # чтобы контейнер мог прочитать (только для демо)
cd ..

echo; echo "=== 2. Запуск приложения по HTTPS (docker compose) ==="
docker compose -f docker-compose.yml -f docker-compose.tls.yml up --build -d --force-recreate
ready=0
for i in $(seq 1 40); do
  if curl -skf https://localhost:8443/health >/dev/null 2>&1; then ready=1; break; fi
  sleep 2
done
if [ "$ready" != 1 ]; then
  echo "Приложение не поднялось. Логи:"
  docker compose -f docker-compose.yml -f docker-compose.tls.yml ps
  docker compose -f docker-compose.yml -f docker-compose.tls.yml logs app --tail 30
  exit 1
fi

echo; echo "=== 3. Запрос с доверенным CA: должно работать ==="
if ! curl -sS --ssl-no-revoke --cacert certs/ca.crt https://localhost:8443/health; then
  echo "(curl не принял --cacert, проверяем через openssl s_client)"
  printf 'GET /health HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n' \
    | openssl s_client -connect localhost:8443 -CAfile certs/ca.crt -verify_return_error -quiet 2>/dev/null | tail -1
fi
echo

echo; echo "=== 4. Запрос БЕЗ доверия к CA: должна быть ошибка сертификата ==="
curl -sS https://localhost:8443/health || echo "(ожидаемо: сертификат не доверенный)"

echo; echo "=== 5. Обычный HTTP на HTTPS-порт: должен быть отказ ==="
curl -sS http://localhost:8443/health || echo "(ожидаемо: сервер говорит только по TLS)"

echo; echo "=== 6. Параметры TLS-рукопожатия (openssl s_client) ==="
openssl s_client -connect localhost:8443 -CAfile certs/ca.crt -verify_return_error </dev/null 2>&1 \
  | grep -E "Protocol|Cipher is|Verification|Verify return|subject=|issuer=|Peer signature|Server Temp Key" || true

echo; echo "Остановка: docker compose -f docker-compose.yml -f docker-compose.tls.yml down"
