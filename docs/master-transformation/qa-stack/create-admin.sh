#!/usr/bin/env bash
# Creates/refreshes qa_admin in lm_qa only; password read from .qa-credentials.
set -euo pipefail
Q="$(cd "$(dirname "$0")" && pwd)"; R="$(cd "$Q/../../.." && pwd)"
export DB_NAME=lm_qa DB_USER=${DB_USER:-lmanagement} DB_PASS=${DB_PASS:-lmanagement} DB_HOST=localhost REDIS_URL=redis://127.0.0.1:6379/9
export QA_PW="$(sed -n 's/^password=//p' "$Q/.qa-credentials")"
"$R/backend/.venv/bin/python" "$R/backend/manage.py" shell -c "
import os
from django.db import connection
assert connection.settings_dict['NAME']=='lm_qa'
from django.contrib.auth import get_user_model
U=get_user_model(); u,_=U.objects.get_or_create(username='qa_admin',defaults={'email':'qa_admin@example.test'})
u.is_superuser=u.is_staff=u.is_active=True; u.set_password(os.environ['QA_PW']); u.save(); print('ok',u.pk)"
