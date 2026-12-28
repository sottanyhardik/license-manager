"""nginx `add_header` in a location REPLACES every server-level add_header, so a location that sets its own
(e.g. Cache-Control on /index.html) silently loses X-Frame-Options, nosniff, HSTS ...

Each location that defines add_header must repeat every server-level header with the identical directive.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONFS = sorted([*ROOT.glob("nginx-*.conf"), ROOT / "master-data-service/deploy/nginx-mds.conf"])


def _blocks(text):
    """Yield (kind, {add_header directive -> normalised text}) per server/location block (own directives only)."""
    stack, out = [], []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.endswith("{"):
            kind = line.split()[0]
            stack.append({"kind": kind, "name": line, "headers": {}})
            continue
        if line == "}":
            out.append(stack.pop())
            continue
        m = re.match(r'add_header\s+(\S+)\s+(.+?);$', line)
        if m and stack:
            stack[-1]["headers"][m.group(1).lower()] = re.sub(r"\s+", " ", line)
    return out


@pytest.mark.parametrize("conf", CONFS, ids=lambda p: p.name)
def test_locations_with_add_header_repeat_the_server_level_security_headers(conf):
    blocks = _blocks(conf.read_text())
    servers = [b for b in blocks if b["kind"] == "server"]
    if not servers:
        pytest.skip("snippet without a server block")
    for server in servers:
        security = {k: v for k, v in server["headers"].items() if k != "cache-control"}
        if not security:
            continue
        for loc in (b for b in blocks if b["kind"] == "location"):
            if not loc["headers"]:
                continue
            missing = {k: v for k, v in security.items() if loc["headers"].get(k) != v}
            assert not missing, f"{conf.name}: `{loc['name']}` drops inherited headers: {sorted(missing)}"
