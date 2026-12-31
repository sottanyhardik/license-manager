#!/usr/bin/env bash
# Second Django (:8001, DB lm_qa) + second vite (:5174 -> :8001). Does not touch :8000/:5173.
set -euo pipefail
Q="$(cd "$(dirname "$0")" && pwd)"; R="$(cd "$Q/../../.." && pwd)"
for p in 8001 5174; do lsof -ti tcp:$p >/dev/null 2>&1 && { echo "port $p busy"; exit 1; }; done
export DB_NAME=lm_qa DB_USER=${DB_USER:-lmanagement} DB_PASS=${DB_PASS:-lmanagement} DB_HOST=localhost DB_PORT=5432
export REDIS_URL=redis://127.0.0.1:6379/9 MEDIA_ROOT="$Q/media" DEBUG=true
export CORS_ALLOWED_ORIGINS=http://localhost:5174,http://127.0.0.1:5174
export CSRF_TRUSTED_ORIGINS=http://localhost:5174,http://127.0.0.1:5174
mkdir -p "$Q/media"
PY="$R/backend/.venv/bin/python"
[ "$("$PY" "$R/backend/manage.py" shell -c "from django.db import connection as c;print(c.settings_dict['NAME'])" 2>/dev/null | tail -1)" = lm_qa ] || { echo "DB name check failed"; exit 1; }
nohup "$PY" "$R/backend/manage.py" runserver 127.0.0.1:8001 --noreload >"$Q/django.log" 2>&1 & echo $! >"$Q/django.pid"
# process env beats frontend/.env: empty API URL => relative /api => vite proxy => :8001
cd "$R/frontend"
VITE_API_URL= VITE_API_PROXY_TARGET=http://127.0.0.1:8001 nohup node_modules/.bin/vite --host 127.0.0.1 --port 5174 --strictPort >"$Q/vite.log" 2>&1 & echo $! >"$Q/vite.pid"
echo "started: django :8001 (pid $(cat "$Q/django.pid")), vite :5174 (pid $(cat "$Q/vite.pid"))"
