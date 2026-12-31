#!/usr/bin/env bash
# Stops only the PIDs recorded by start.sh.
Q="$(cd "$(dirname "$0")" && pwd)"
for f in django vite; do [ -f "$Q/$f.pid" ] && kill "$(cat "$Q/$f.pid")" 2>/dev/null; rm -f "$Q/$f.pid"; done; echo stopped
