import pytest
from mcp.server.auth.provider import AccessToken
from starlette.testclient import TestClient

from yandex_mail_mcp.server import Verifier, create_app

RESOURCE = "https://mail.example.test/mcp"
HEADERS = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def client(monkeypatch):
    for key, value in {
        "MCP_RESOURCE": RESOURCE,
        "OIDC_ISSUER": "https://id.example.test/",
        "OIDC_JWKS": "https://id.example.test/jwks",
        "OIDC_SUBJECT": "owner",
        "OIDC_CLIENT_ID": "test-client",
        "MAIL_LOGIN": "mail@example.test",
    }.items():
        monkeypatch.setenv(key, value)

    async def verify(self, token):
        if token not in {"reader", "no-scope"}:
            return None
        return AccessToken(
            token=token,
            client_id="test-client",
            scopes=["mail.read"] if token == "reader" else [],
            resource=RESOURCE,
            subject="owner",
        )

    monkeypatch.setattr(Verifier, "verify_token", verify)
    with TestClient(create_app(), base_url=RESOURCE.removesuffix("/mcp")) as transport:
        yield transport


def rpc(client, method, params=None, token=None, **headers):
    request_headers = HEADERS | headers
    if token:
        request_headers["Authorization"] = f"Bearer {token}"
    return client.post(
        "/mcp",
        headers=request_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
    )


def test_initialize_and_discover(client):
    response = rpc(
        client,
        "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
        token="reader",
    )
    assert response.status_code == 200
    assert response.json()["result"]["serverInfo"]["name"] == "Yandex Mail"
    tools = rpc(client, "tools/list", token="reader").json()["result"]["tools"]
    assert len(tools) == 6
    assert all(tool["annotations"]["readOnlyHint"] for tool in tools)
    assert {tool["name"] for tool in tools} >= {
        "search_emails",
        "get_email",
        "list_folders",
    }


def test_auth_and_discovery(client):
    denied = rpc(client, "tools/list")
    assert denied.status_code == 401
    assert "resource_metadata=" in denied.headers["www-authenticate"]
    assert rpc(client, "tools/list", token="no-scope").status_code == 403
    assert (
        rpc(
            client, "tools/list", token="reader", Origin="https://bad.example"
        ).status_code
        == 403
    )
    metadata = client.get("/.well-known/oauth-protected-resource/mcp")
    assert metadata.status_code == 200
    assert metadata.json()["resource"] == RESOURCE


def test_verifier_checks_signed_claims(monkeypatch):
    from datetime import UTC, datetime
    from types import SimpleNamespace

    import anyio
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    issuer = "https://id.example.test/"
    verifier = Verifier(issuer, RESOURCE, issuer + "jwks", "owner", "test-client")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        verifier.keys,
        "get_signing_key_from_jwt",
        lambda token: SimpleNamespace(key=key.public_key()),
    )
    now = int(datetime.now(UTC).timestamp())
    signed_claims = {
        "iss": issuer,
        "aud": RESOURCE,
        "sub": "owner",
        "client_id": "test-client",
        "scope": "mail.read",
        "iat": now,
        "exp": now + 60,
    }

    def encode(overrides, typ="at+jwt"):
        return jwt.encode(
            signed_claims | overrides, key, algorithm="RS256", headers={"typ": typ}
        )

    assert anyio.run(verifier.verify_token, encode({})) is not None
    for invalid in (
        encode({"aud": issuer}),
        encode({"sub": "other"}),
        encode({"client_id": "other"}),
        encode({"exp": now - 1}),
        encode({}, typ="JWT"),
    ):
        assert anyio.run(verifier.verify_token, invalid) is None
