#!/usr/bin/env bash
# Mock-only zero-argument contract tests for the established auto deploy flow.
# No command in this file opens a network connection or uses a real credential.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin" "$TMP/repo/scripts/deployment"
cp "$ROOT/scripts/deployment/auto-deploy.sh" "$TMP/repo/scripts/deployment/"
git -C "$TMP/repo" init -q
git -C "$TMP/repo" add scripts/deployment/auto-deploy.sh
git -C "$TMP/repo" -c user.name=test -c user.email=test@example.invalid commit -qm fixture
SCRIPT="$TMP/repo/scripts/deployment/auto-deploy.sh"

cat > "$TMP/bin/ssh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf 'ssh\n' >> "$DEPLOY_TEST_EVENTS"
printf '%s\n' "${@: -2:1}" >> "$DEPLOY_TEST_SSH_ARGS"
count=$(grep -c '^' "$DEPLOY_TEST_EVENTS")
cat >/dev/null || true
[[ "${MOCK_SSH_FAILURE_EVENT:-0}" != "$count" ]] || exit 42
EOF
cat > "$TMP/bin/scp" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf 'scp\n' >> "$DEPLOY_TEST_EVENTS"
EOF
cat > "$TMP/bin/curl" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf 'curl\n' >> "$DEPLOY_TEST_EVENTS"
printf '200'
EOF
cat > "$TMP/bin/sshpass" <<'EOF'
#!/usr/bin/env bash
shift
exec "$@"
EOF
chmod +x "$TMP/bin/"*

run_deploy() {
  (
    cd "$TMP/repo"
    # A tracked modification is intentional: the operator contract must not
    # reject a normal dirty worktree or alter it in order to proceed.
    printf 'operator change\n' >> deployment-note.txt
    env PATH="$TMP/bin:$PATH" \
      DEPLOY_TEST_EVENTS="$TMP/events" \
      DEPLOY_TEST_SSH_ARGS="$TMP/ssh-args" \
      DEPLOY_PASSWORD='not-a-real-secret' \
      bash "$SCRIPT" </dev/null
  )
}

rm -f "$TMP/events" "$TMP/ssh-args"
run_deploy >"$TMP/output" 2>&1

# The default deploy reaches only the new server, then checks its health.
[[ $(cat "$TMP/ssh-args") == django@168.144.157.41 ]]
[[ $(cat "$TMP/events") == $'ssh\ncurl' ]]
grep -Fq 'Deployed: 168.144.157.41 → https://license-manager.duckdns.org' "$TMP/output"
! grep -Fq 'not-a-real-secret' "$TMP/output"

# A remote-stage failure must return a non-zero result and skip health checks.
rm -f "$TMP/events" "$TMP/ssh-args"
if (
  cd "$TMP/repo"
  env PATH="$TMP/bin:$PATH" \
    DEPLOY_TEST_EVENTS="$TMP/events" \
    DEPLOY_TEST_SSH_ARGS="$TMP/ssh-args" \
    DEPLOY_PASSWORD='not-a-real-secret' \
    MOCK_SSH_FAILURE_EVENT=1 \
    bash "$SCRIPT" </dev/null
) >"$TMP/failure-output" 2>&1; then
  echo 'expected mocked remote deployment failure' >&2
  exit 1
fi
[[ $(cat "$TMP/events") == ssh ]]
! grep -Fq 'not-a-real-secret' "$TMP/failure-output"

echo 'auto-deploy zero-argument mock contract: passed'
