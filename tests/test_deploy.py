import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

UPDATE = Path(__file__).resolve().parents[1] / "deploy" / "update"


@pytest.mark.skipif(
    not all(shutil.which(program) for program in ("jq", "openssl", "flock")),
    reason="Deployment requires jq, OpenSSL and flock",
)
def test_failed_deployment_rolls_back_and_blocks_retry(tmp_path):
    root = tmp_path
    binaries = root / "bin"
    assets = root / "assets"
    binaries.mkdir()
    assets.mkdir()
    key = root / "test-key.pem"
    subprocess.run(
        ["openssl", "genpkey", "-quiet", "-algorithm", "RSA", "-out", key], check=True
    )
    subprocess.run(
        ["openssl", "pkey", "-in", key, "-pubout", "-out", root / "release-public.pem"],
        check=True,
    )
    for suffix, version in (("1", "v1.0.0"), ("2", "v1.0.1")):
        directory = assets / version
        directory.mkdir()
        compose = directory / "compose.yaml"
        compose.write_text(f"# fixture {version}\n")
        manifest = {
            "schema": 1,
            "repository": "zzizganov/yandex-mail-mcp",
            "version": version,
            "image": f"ghcr.io/zzizganov/yandex-mail-mcp@sha256:{suffix * 64}",
            "commit": "a" * 40,
            "compose_sha256": hashlib.sha256(compose.read_bytes()).hexdigest(),
        }
        (directory / "deploy.json").write_text(json.dumps(manifest))
        subprocess.run(
            [
                "openssl",
                "dgst",
                "-sha256",
                "-sign",
                key,
                "-out",
                directory / "deploy.sig",
                directory / "deploy.json",
            ],
            check=True,
        )
    scripts = {
        "gh": """if [[ "$1" == api ]]; then cat "$FIXTURE/target"; exit; fi
version=$3
while [[ "$1" != --dir ]]; do shift; done
cp "$FIXTURE/assets/$version/"* "$2"
""",
        "docker": """printf '%s %s\n' "$MCP_IMAGE" "$*" >> "$FIXTURE/docker.log"
if [[ "$*" == *" up "* && "$MCP_IMAGE" == *22222222 ]]; then exit 1; fi
""",
        "curl": """if [[ "$*" == *"/mcp" ]]; then printf 401; fi
""",
    }
    for name, body in scripts.items():
        path = binaries / name
        path.write_text(f"#!/usr/bin/env bash\nset -e\n{body}")
        path.chmod(0o700)
    (root / "github-token").write_text("test-token\n")
    environment = os.environ | {
        "MCP_DEPLOY_DIR": str(root),
        "MCP_SMOKE_URL": "http://127.0.0.1:18783",
        "MCP_SMOKE_HOST": "test.example",
        "FIXTURE": str(root),
        "PATH": f"{binaries}:{os.environ['PATH']}",
    }

    (root / "target").write_text("v1.0.0\n")
    subprocess.run([UPDATE], env=environment, check=True)
    (root / "target").write_text("v1.0.1\n")
    failed = subprocess.run([UPDATE], env=environment, check=False)
    assert failed.returncode == 1
    assert (root / "state/current").read_text().strip() == "v1.0.0"
    assert (root / "state/failed/v1.0.1").is_file()
    assert "rolled back to v1.0.0" in (root / "state/history").read_text()
    assert "11111111" in (root / "docker.log").read_text().splitlines()[-1]
    before = (root / "docker.log").read_bytes()
    subprocess.run([UPDATE], env=environment, check=True)
    assert (root / "docker.log").read_bytes() == before
