#!/usr/bin/env bash
# Drops ONLY the database named exactly lm_qa.
set -euo pipefail
[ "${1:-lm_qa}" = "lm_qa" ] || { echo "REFUSING: only lm_qa may be dropped"; exit 1; }
export PGHOST=${DB_HOST:-localhost} PGUSER=${DB_USER:-lmanagement} PGPASSWORD=${DB_PASS:-lmanagement}
psql -d postgres -qc "drop database if exists lm_qa with (force)"
echo "dropped lm_qa"
