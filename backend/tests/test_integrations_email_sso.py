"""Phase 3 tests: Webhook ingestion, Carrier/TMS adapter, Email/SMTP delivery, and OIDC SSO."""

import hashlib
import hmac
import json
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str = "DemoPassword123!") -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_webhook_hmac_ingestion_idempotency_and_carrier_sync(client: TestClient) -> None:
    ops_token = _login(client, "ops.manager@cargoflow.demo")
    coord_token = _login(client, "coordinator@cargoflow.demo")

    # Coordinator cannot create integration endpoints
    forbidden = client.post(
        "/api/v1/integrations/endpoints",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={"name": "Maersk EDI", "provider_type": "carrier", "provider_name": "maersk"},
    )
    assert forbidden.status_code == 403

    # Ops manager creates endpoint and receives signing secret once
    ep_resp = client.post(
        "/api/v1/integrations/endpoints",
        headers={"Authorization": f"Bearer {ops_token}"},
        json={"name": "Maersk Webhook", "provider_type": "carrier", "provider_name": "maersk"},
    )
    assert ep_resp.status_code == 201
    ep_data = ep_resp.json()
    ep_id = ep_data["id"]
    signing_secret = ep_data["signing_secret"]
    assert signing_secret.startswith("whsec_")

    # List endpoints does not leak raw secret
    list_eps = client.get(
        "/api/v1/integrations/endpoints",
        headers={"Authorization": f"Bearer {ops_token}"},
    ).json()
    assert "signing_secret" not in list_eps[0]
    assert list_eps[0]["secret_preview"].startswith("whse")

    # Create shipment to target with webhook
    ship_resp = client.post(
        "/api/v1/shipments",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={
            "shipment_reference": "SHP-WH-001",
            "origin": "Ningbo, CN",
            "destination": "Dubai Jebel Ali, AE",
            "transport_mode": "ocean",
        },
    )
    assert ship_resp.status_code == 201
    ship_id = ship_resp.json()["id"]

    body_dict = {
        "external_event_id": "evt-maersk-9001",
        "event_type": "vessel_delayed",
        "shipment_reference": "SHP-WH-001",
        "description": "Port congestion at transshipment hub (+3 days).",
        "location": "Singapore, SG",
        "new_status": "delayed",
    }
    raw_body = json.dumps(body_dict).encode("utf-8")

    # Invalid signature rejected
    bad_sig = client.post(
        f"/api/v1/integrations/webhooks/{ep_id}",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-CargoFlow-Signature": "sha256=deadbeef"},
    )
    assert bad_sig.status_code == 401

    # Valid HMAC-SHA256 signature accepted
    sig = hmac.new(signing_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    ok_wh = client.post(
        f"/api/v1/integrations/webhooks/{ep_id}",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-CargoFlow-Signature": f"sha256={sig}"},
    )
    assert ok_wh.status_code == 200
    assert ok_wh.json()["status"] == "processed"

    # Shipment status updated to delayed
    ship_detail = client.get(
        f"/api/v1/shipments/{ship_id}",
        headers={"Authorization": f"Bearer {coord_token}"},
    ).json()
    assert ship_detail["status"] == "delayed"

    # Idempotent duplicate returns same webhook event without error
    dup_wh = client.post(
        f"/api/v1/integrations/webhooks/{ep_id}",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-CargoFlow-Signature": f"sha256={sig}"},
    )
    assert dup_wh.status_code == 200
    assert dup_wh.json()["id"] == ok_wh.json()["id"]

    # Carrier adapter sync records tracking event
    sync_resp = client.post(
        f"/api/v1/integrations/sync-carrier/{ship_id}?provider_name=maersk_edi_adapter",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["event_recorded"] is True


def test_email_dispatch_respects_approval_gate_and_smtp_mode(client: TestClient, monkeypatch) -> None:
    coord_token = _login(client, "coordinator@cargoflow.demo")
    ops_token = _login(client, "ops.manager@cargoflow.demo")

    ship_id = client.post(
        "/api/v1/shipments",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={
            "shipment_reference": "SHP-MAIL-001",
            "origin": "Shanghai, CN",
            "destination": "Dubai Jebel Ali, AE",
            "transport_mode": "ocean",
        },
    ).json()["id"]

    exc_id = client.post(
        "/api/v1/exceptions",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={
            "shipment_id": ship_id,
            "exception_type": "quantity_mismatch",
            "severity": "high",
            "title": "Invoice variance on SHP-MAIL-001",
            "description": "Quantity discrepancy requires supplier notice.",
        },
    ).json()["id"]

    draft = client.post(
        f"/api/v1/exceptions/{exc_id}/communications/draft",
        headers={"Authorization": f"Bearer {coord_token}"},
        json={"channel": "customer_email", "recipient": "supplier@example.demo"},
    ).json()
    draft_id = draft["id"]

    # Unapproved draft cannot be dispatched
    blocked = client.post(
        f"/api/v1/communications/{draft_id}/send",
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert blocked.status_code == 409

    # Approve via approvals endpoint
    approvals = client.get(
        "/api/v1/approvals?status=pending",
        headers={"Authorization": f"Bearer {ops_token}"},
    ).json()
    comm_approval = next(a for a in approvals if a["communication_draft_id"] == draft_id)
    approved = client.post(
        f"/api/v1/approvals/{comm_approval['id']}/approve",
        headers={"Authorization": f"Bearer {ops_token}"},
        json={"comments": "Approved for supplier dispatch"},
    )
    assert approved.status_code == 200

    # Test SMTP dispatch path with mocked smtplib.SMTP
    from app.core.config import get_settings

    monkeypatch.setenv("EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.local")
    monkeypatch.setenv("SMTP_PORT", "587")
    get_settings.cache_clear()
    try:
        mock_smtp = MagicMock()
        with patch("app.services.email_service.smtplib.SMTP", return_value=mock_smtp):
            mock_smtp.__enter__.return_value = mock_smtp
            sent_resp = client.post(
                f"/api/v1/communications/{draft_id}/send",
                headers={"Authorization": f"Bearer {ops_token}"},
            )
        assert sent_resp.status_code == 200
        assert sent_resp.json()["status"] == "sent"
        assert mock_smtp.send_message.called
    finally:
        monkeypatch.delenv("EMAIL_PROVIDER", raising=False)
        monkeypatch.delenv("SMTP_HOST", raising=False)
        monkeypatch.delenv("SMTP_PORT", raising=False)
        get_settings.cache_clear()


def test_sso_config_and_disabled_exchange(client: TestClient) -> None:
    cfg = client.get("/api/v1/auth/sso/config")
    assert cfg.status_code == 200
    assert cfg.json()["enabled"] is False
    assert cfg.json()["state"] is None

    exch = client.post("/api/v1/auth/sso/exchange", json={"code": "dummy-code"})
    assert exch.status_code == 503


def test_sso_exchange_security_controls(client: TestClient, monkeypatch) -> None:
    import httpx
    from app.core.config import get_settings

    monkeypatch.setenv("OIDC_ENABLED", "true")
    monkeypatch.setenv("OIDC_CLIENT_ID", "cargoflow-client")
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "super-secret-oidc")
    monkeypatch.setenv("OIDC_AUTHORIZE_URL", "https://idp.example.local/authorize")
    monkeypatch.setenv("OIDC_TOKEN_URL", "https://idp.example.local/token")
    monkeypatch.setenv("OIDC_USERINFO_URL", "https://idp.example.local/userinfo")
    monkeypatch.setenv("OIDC_REDIRECT_URI", "https://app.example.local/sso/callback")
    get_settings.cache_clear()
    try:
        cfg = client.get("/api/v1/auth/sso/config")
        assert cfg.status_code == 200
        state = cfg.json()["state"]
        assert isinstance(state, str) and len(state) > 10

        # Missing or forged state rejected (CSRF protection)
        assert client.post("/api/v1/auth/sso/exchange", json={"code": "c1"}).status_code == 401
        assert (
            client.post("/api/v1/auth/sso/exchange", json={"code": "c1", "state": "forged"}).status_code
            == 401
        )

        # Mismatched redirect_uri rejected
        assert (
            client.post(
                "/api/v1/auth/sso/exchange",
                json={
                    "code": "c1",
                    "state": state,
                    "redirect_uri": "https://evil.example.com/callback",
                },
            ).status_code
            == 401
        )

        # Unverified email rejected (account takeover protection)
        mock_http = MagicMock()
        mock_http.__enter__.return_value = mock_http
        token_resp = MagicMock(status_code=200)
        token_resp.json.return_value = {"access_token": "oidc-tok"}
        unverified_resp = MagicMock(status_code=200)
        unverified_resp.json.return_value = {
            "email": "ops.manager@cargoflow.demo",
            "email_verified": False,
        }
        mock_http.post.return_value = token_resp
        mock_http.get.return_value = unverified_resp
        with patch("httpx.Client", return_value=mock_http):
            resp_unverified = client.post(
                "/api/v1/auth/sso/exchange",
                json={
                    "code": "c1",
                    "state": state,
                    "redirect_uri": "https://app.example.local/sso/callback",
                },
            )
        assert resp_unverified.status_code == 403

        # Unreachable IdP returns 502 cleanly
        err_http = MagicMock()
        err_http.__enter__.return_value = err_http
        err_http.post.side_effect = httpx.ConnectError("down")
        with patch("httpx.Client", return_value=err_http):
            resp_down = client.post(
                "/api/v1/auth/sso/exchange",
                json={"code": "c1", "state": state},
            )
        assert resp_down.status_code == 502

        # Verified email succeeds and forwards configured redirect_uri
        verified_resp = MagicMock(status_code=200)
        verified_resp.json.return_value = {
            "email": "ops.manager@cargoflow.demo",
            "email_verified": True,
        }
        mock_http.get.return_value = verified_resp
        with patch("httpx.Client", return_value=mock_http):
            ok_resp = client.post(
                "/api/v1/auth/sso/exchange",
                json={"code": "c1", "state": state},
            )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["user"]["email"] == "ops.manager@cargoflow.demo"
        posted_data = mock_http.post.call_args.kwargs["data"]
        assert posted_data["redirect_uri"] == "https://app.example.local/sso/callback"
    finally:
        for var in (
            "OIDC_ENABLED",
            "OIDC_CLIENT_ID",
            "OIDC_CLIENT_SECRET",
            "OIDC_AUTHORIZE_URL",
            "OIDC_TOKEN_URL",
            "OIDC_USERINFO_URL",
            "OIDC_REDIRECT_URI",
        ):
            monkeypatch.delenv(var, raising=False)
        get_settings.cache_clear()
