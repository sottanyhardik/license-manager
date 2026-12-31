#!/usr/bin/env bash
# Create throwaway DB lm_qa from a READ-ONLY pg_dump of lmanagement. Refuses if lm_qa exists.
set -euo pipefail
export PGHOST=${DB_HOST:-localhost} PGUSER=${DB_USER:-lmanagement} PGPASSWORD=${DB_PASS:-lmanagement}
QA=lm_qa
exists=$(psql -d postgres -Atc "select 1 from pg_database where datname='$QA'")
[ -z "$exists" ] || { echo "REFUSING: $QA already exists (run drop-db.sh first)"; exit 1; }
psql -d postgres -qc "create database $QA"
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
pg_dump -Fc -d lmanagement -f "$D/src.dump"          # read-only on source
pg_restore --no-owner --no-privileges -d $QA "$D/src.dump"
echo "created $QA"
