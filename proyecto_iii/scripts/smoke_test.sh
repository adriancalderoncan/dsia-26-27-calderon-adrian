#!/usr/bin/env bash
# smoke test contra el servicio, en local o en la URL de Render
# uso   bash scripts/smoke_test.sh http://127.0.0.1:8000
set -euo pipefail
BASE=${1:-http://127.0.0.1:8000}

# 90 segundos por si el plan gratuito de Render esta dormido
curl -sf --max-time 90 "$BASE/health" | grep -q '"status"'
echo "health OK"

curl -sf --max-time 60 -X POST "$BASE/analyze" -H 'Content-Type: application/json' \
  -d '{"fecha":"2022/09/01 10:00","banco_origen":"070","cuenta_origen":"100428660","banco_destino":"001","cuenta_destino":"8000ECA90","importe_recibido":1500.5,"moneda_recibida":"US Dollar","importe_pagado":1500.5,"moneda_pago":"US Dollar","formato_pago":"ACH"}' \
  | grep -q '"probabilidad"'
echo "analyze OK"

# una entrada mal tiene que dar 400 y no 500
codigo=$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 -X POST "$BASE/analyze" -H 'Content-Type: application/json' -d '{}')
test "$codigo" = "400"
echo "analyze con entrada mal da 400 OK"

curl -sf --max-time 30 "$BASE/" | grep -q "Detector de blanqueo"
echo "dashboard OK"

echo OK
