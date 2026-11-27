from datetime import datetime, timedelta, timezone
import json
import uuid
import jwt
import pytest
from fastapi.testclient import TestClient
import httpx

from app.core import auth
from app.core.auth import (
    AnonymousPrincipal,
    AuthenticatedUserPrincipal,
    issue_token,
    verify_token,
)
from app.core.config import settings
from app.core.db import DataRepository
from app.core.security import RateLimiter
from app.main import app
from app.models.domain import Machine, Tariff
from app.routers import billing, optimize, session, sites

TEST_SECRET = "test-only-signing-secret-with-at-least-32-bytes"
TEST_JWT_SECRET = "supabase-test-jwt-secret-at-least-32-bytes"
DEMO_SITE_ID = "00000000-0000-0000-0000-000000000001"


def make_user_token(user_id: str, email: str, expires_in: int = 3600) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "email": email,
        "role": "authenticated",
        "aud": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    return jwt.encode(claims, TEST_JWT_SECRET, algorithm="HS256")


@pytest.fixture
def auth_client(monkeypatch):
    test_repo = DataRepository(storage_mode="memory")
    monkeypatch.setattr(settings, "SESSION_SIGNING_SECRET", TEST_SECRET)
    monkeypatch.setattr(settings, "SESSION_TOKEN_TTL_SECONDS", 3600)
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://arbynuljusfpsrbforbh.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "mock-service-role-key-for-test")
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setattr(session, "issuance_limiter", RateLimiter(max_requests=100, window_seconds=60.0))
    monkeypatch.setattr(session, "auth_limiter", RateLimiter(max_requests=100, window_seconds=60.0))
    for module in (session, sites, optimize, billing):
        monkeypatch.setattr(module, "repo", test_repo)
    return TestClient(app), test_repo


# =====================================================================
# 1. Token Verification: Anonymous vs Authenticated Principals
# =====================================================================

def test_token_verification_anonymous(auth_client):
    subject = str(uuid.uuid4())
    site_id = str(uuid.uuid4())
    token, expires_at = issue_token(subject, site_id)

    principal = verify_token(token)
    assert isinstance(principal, AnonymousPrincipal)
    assert principal.subject == subject
    assert principal.site_id == site_id
    assert principal.is_authenticated is False
    assert principal.expires_at == expires_at


def test_token_verification_authenticated(auth_client):
    user_id = str(uuid.uuid4())
    email = "engineer@example.com"
    token = make_user_token(user_id, email)

    principal = verify_token(token)
    assert isinstance(principal, AuthenticatedUserPrincipal)
    assert principal.user_id == user_id
    assert principal.email == email
    assert principal.role == "authenticated"
    assert principal.is_authenticated is True


def test_token_verification_expired_raises_401(auth_client):
    user_id = str(uuid.uuid4())
    token = make_user_token(user_id, "expired@example.com", expires_in=-10)

    with pytest.raises(auth.HTTPException) as exc_info:
        verify_token(token)
    assert exc_info.value.status_code == 401


def test_token_verification_invalid_format_raises_401(auth_client):
    with pytest.raises(auth.HTTPException) as exc_info:
        verify_token("not-a-valid-jwt-token")
    assert exc_info.value.status_code == 401


def test_forged_unsigned_jwt_rejected_without_credentials(monkeypatch):
    """CRITICAL regression: Unsigned/forged JWTs must never be accepted."""
    monkeypatch.setattr(settings, "SUPABASE_URL", "")
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", "")
    monkeypatch.setattr(settings, "SESSION_SIGNING_SECRET", TEST_SECRET)

    # Forged token containing sub and email signed with arbitrary attacker key
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "email": "attacker@evil.com", "role": "authenticated", "exp": 4000000000},
        "attacker-arbitrary-key",
        algorithm="HS256"
    )

    with pytest.raises(auth.HTTPException) as exc:
        verify_token(forged)
    assert exc.value.status_code == 401


# =====================================================================
# 2. Registration Flow (Success, Duplicate, Outage Guard)
# =====================================================================

def test_registration_success(auth_client, monkeypatch):
    client, test_repo = auth_client
    new_user_id = str(uuid.uuid4())
    user_email = "new_manufacturer@sunsync.ai"
    user_token = make_user_token(new_user_id, user_email)

    def mock_post(url, *args, **kwargs):
        url_str = str(url)
        if "/admin/users" in url_str:
            return httpx.Response(
                201,
                json={"id": new_user_id, "email": user_email, "user_metadata": {"full_name": "Test Factory"}},
                request=httpx.Request("POST", url),
            )
        if "/token?grant_type=password" in url_str:
            return httpx.Response(
                200,
                json={
                    "access_token": user_token,
                    "token_type": "bearer",
                    "expires_in": 3600,
                    "user": {"id": new_user_id, "email": user_email, "user_metadata": {"full_name": "Test Factory"}, "role": "authenticated"},
                },
                request=httpx.Request("POST", url),
            )
        return httpx.Response(404, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", mock_post)

    resp = client.post("/auth/register", json={
        "email": user_email,
        "password": "Password123!",
        "full_name": "Test Factory"
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["access_token"] == user_token
    assert data["user"]["id"] == new_user_id
    assert data["user"]["email"] == user_email
    assert data["user"]["role"] == "authenticated"


def test_registration_duplicate_email_returns_409(auth_client, monkeypatch):
    client, test_repo = auth_client

    def mock_post(url, *args, **kwargs):
        if "/admin/users" in str(url):
            return httpx.Response(
                422,
                text="A user with this email address has already been registered",
                request=httpx.Request("POST", url),
            )
        return httpx.Response(404, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", mock_post)

    resp = client.post("/auth/register", json={
        "email": "existing@sunsync.ai",
        "password": "Password123!",
    })
    assert resp.status_code == 409
    assert "already exists" in resp.json()["detail"]


def test_registration_outage_guard_returns_503(auth_client, monkeypatch):
    client, test_repo = auth_client
    test_repo._db_degraded = True
    test_repo._db_connected = False

    def fail_on_http_call(*args, **kwargs):
        pytest.fail("Supabase Auth HTTP request must not be made when database is degraded.")

    monkeypatch.setattr(httpx, "post", fail_on_http_call)

    resp = client.post("/auth/register", json={
        "email": "user@sunsync.ai",
        "password": "Password123!",
    })
    assert resp.status_code == 503
    assert "currently unavailable" in resp.json()["detail"].lower()


def test_registration_cannot_claim_without_anonymous_token_proof(auth_client, monkeypatch):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    user_email = "newbie@sunsync.ai"
    user_token = make_user_token(user_id, user_email)

    def mock_post(url, *args, **kwargs):
        url_str = str(url)
        if "/admin/users" in url_str:
            return httpx.Response(201, json={"id": user_id, "email": user_email}, request=httpx.Request("POST", url))
        if "/token?grant_type=password" in url_str:
            return httpx.Response(200, json={"access_token": user_token, "user": {"id": user_id, "email": user_email}}, request=httpx.Request("POST", url))
        return httpx.Response(404, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", mock_post)

    # Attempting to claim with site_id but NO proof token
    resp = client.post("/auth/register", json={
        "email": user_email,
        "password": "Password123!",
        "claim_site_id": str(uuid.uuid4())
    })
    assert resp.status_code == 400
    assert "claim_anonymous_token" in resp.json()["detail"]


# =====================================================================
# 3. Login Flow (Success, Invalid Credentials, Outage Guard)
# =====================================================================

def test_login_success(auth_client, monkeypatch):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    user_email = "plant_manager@sunsync.ai"
    user_token = make_user_token(user_id, user_email)

    def mock_post(url, *args, **kwargs):
        if "/token?grant_type=password" in str(url):
            return httpx.Response(
                200,
                json={
                    "access_token": user_token,
                    "token_type": "bearer",
                    "expires_in": 3600,
                    "user": {"id": user_id, "email": user_email, "role": "authenticated"},
                },
                request=httpx.Request("POST", url),
            )
        return httpx.Response(404, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", mock_post)

    resp = client.post("/auth/login", json={
        "email": user_email,
        "password": "CorrectPassword123!",
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["access_token"] == user_token
    assert data["user"]["id"] == user_id


def test_login_invalid_credentials_returns_401(auth_client, monkeypatch):
    client, test_repo = auth_client

    def mock_post(url, *args, **kwargs):
        if "/token?grant_type=password" in str(url):
            return httpx.Response(
                400,
                json={"error": "invalid_grant", "error_description": "Invalid login credentials"},
                request=httpx.Request("POST", url),
            )
        return httpx.Response(404, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", mock_post)

    resp = client.post("/auth/login", json={
        "email": "user@sunsync.ai",
        "password": "WrongPassword!",
    })
    assert resp.status_code == 401
    assert "Invalid email or password" in resp.json()["detail"]


def test_login_outage_guard_returns_503(auth_client, monkeypatch):
    client, test_repo = auth_client
    test_repo._db_degraded = True
    test_repo._db_connected = False

    def fail_on_http_call(*args, **kwargs):
        pytest.fail("Supabase Auth HTTP request must not be made when database is degraded.")

    monkeypatch.setattr(httpx, "post", fail_on_http_call)

    resp = client.post("/auth/login", json={
        "email": "user@sunsync.ai",
        "password": "Password123!",
    })
    assert resp.status_code == 503
    assert "currently unavailable" in resp.json()["detail"].lower()


def test_login_cannot_claim_without_anonymous_token_proof(auth_client, monkeypatch):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    user_email = "plant_manager@sunsync.ai"
    user_token = make_user_token(user_id, user_email)

    def mock_post(url, *args, **kwargs):
        if "/token?grant_type=password" in str(url):
            return httpx.Response(
                200,
                json={"access_token": user_token, "user": {"id": user_id, "email": user_email}},
                request=httpx.Request("POST", url),
            )
        return httpx.Response(404, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", mock_post)

    resp = client.post("/auth/login", json={
        "email": user_email,
        "password": "CorrectPassword123!",
        "claim_site_id": str(uuid.uuid4()),
    })
    assert resp.status_code == 400
    assert "claim_anonymous_token" in resp.json()["detail"]


# =====================================================================
# 4. Workspace Claiming Flow (Verification, Proof, IDOR Defense, Limits)
# =====================================================================

def test_workspace_claiming_success(auth_client):
    client, test_repo = auth_client

    # 1. Anonymous visitor creates a workspace session
    session_resp = client.post("/auth/session")
    assert session_resp.status_code == 200
    anon_data = session_resp.json()
    anon_token = anon_data["access_token"]
    anon_site_id = anon_data["site_id"]
    anon_headers = {"Authorization": f"Bearer {anon_token}"}

    # 2. Registered user claims the workspace with valid proof
    user_id = str(uuid.uuid4())
    user_email = "claimed_owner@sunsync.ai"
    user_token = make_user_token(user_id, user_email)
    user_headers = {"Authorization": f"Bearer {user_token}"}

    claim_resp = client.post("/auth/claim", headers=user_headers, json={
        "site_id": anon_site_id,
        "anonymous_token": anon_token,
    })
    assert claim_resp.status_code == 200, claim_resp.text
    assert claim_resp.json()["status"] == "claimed"

    # 3. Permanent registered user can now access the site
    user_site_res = client.get(f"/sites/{anon_site_id}", headers=user_headers)
    assert user_site_res.status_code == 200
    assert user_site_res.json()["id"] == anon_site_id

    # 4. IDOR Defense: Stale anonymous token cannot access it anymore
    stale_anon_res = client.get(f"/sites/{anon_site_id}", headers=anon_headers)
    assert stale_anon_res.status_code == 404


def test_claim_endpoint_rejects_missing_mismatched_and_wrong_owner_tokens(auth_client):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    user_token = make_user_token(user_id, "user@sunsync.ai")
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # Setup visitor 1 workspace
    session_1 = client.post("/auth/session").json()
    site_1 = session_1["site_id"]
    token_1 = session_1["access_token"]

    # Setup visitor 2 workspace
    session_2 = client.post("/auth/session").json()
    token_2 = session_2["access_token"]

    # A. Missing anonymous token -> 422 Unprocessable Entity
    resp_missing = client.post("/auth/claim", headers=user_headers, json={"site_id": site_1})
    assert resp_missing.status_code == 422

    # B. Mismatched token (token_2 belongs to site_2, trying to claim site_1) -> 403
    resp_mismatch = client.post("/auth/claim", headers=user_headers, json={
        "site_id": site_1,
        "anonymous_token": token_2,
    })
    assert resp_mismatch.status_code == 403

    # C. Wrong owner: Forge token claiming another subject for site_1 -> 403
    forged_owner_token, _ = issue_token(str(uuid.uuid4()), site_1)
    resp_wrong_owner = client.post("/auth/claim", headers=user_headers, json={
        "site_id": site_1,
        "anonymous_token": forged_owner_token,
    })
    assert resp_wrong_owner.status_code == 403


def test_claim_demo_and_already_claimed_site_protection(auth_client):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    user_token = make_user_token(user_id, "user@sunsync.ai")
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # Attempt to claim DEMO_SITE_ID with validly formatted anonymous token -> 403
    demo_token, _ = issue_token(str(uuid.uuid4()), DEMO_SITE_ID)
    resp_demo = client.post("/auth/claim", headers=user_headers, json={
        "site_id": DEMO_SITE_ID,
        "anonymous_token": demo_token,
    })
    assert resp_demo.status_code == 403

    # Setup visitor workspace and claim by User A
    session_data = client.post("/auth/session").json()
    site_id = session_data["site_id"]
    token = session_data["access_token"]
    client.post("/auth/claim", headers=user_headers, json={"site_id": site_id, "anonymous_token": token})

    # User B attempts to claim the already claimed site -> 404 (safe consistent error)
    user_b_token = make_user_token(str(uuid.uuid4()), "user_b@sunsync.ai")
    resp_reclaim = client.post("/auth/claim", headers={"Authorization": f"Bearer {user_b_token}"}, json={
        "site_id": site_id,
        "anonymous_token": token,
    })
    assert resp_reclaim.status_code == 404


def test_user_site_limit_enforced_during_claiming(auth_client, monkeypatch):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    user_token = make_user_token(user_id, "quota_user@sunsync.ai")
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # Set site limit to 2
    monkeypatch.setattr(settings, "SITE_CREATION_LIMIT_PER_SESSION", 2)

    # User creates 2 sites
    client.post("/sites", headers=user_headers, json={"name": "Factory 1"})
    client.post("/sites", headers=user_headers, json={"name": "Factory 2"})

    # Visitor creates an anonymous workspace
    session_data = client.post("/auth/session").json()
    anon_site_id = session_data["site_id"]
    anon_token = session_data["access_token"]

    # User attempts to claim 3rd site -> 409 Conflict
    claim_resp = client.post("/auth/claim", headers=user_headers, json={
        "site_id": anon_site_id,
        "anonymous_token": anon_token,
    })
    assert claim_resp.status_code == 409
    assert "limit reached" in claim_resp.json()["detail"].lower()

    # Original anonymous site remains intact and accessible by anonymous token
    site_res = client.get(f"/sites/{anon_site_id}", headers={"Authorization": f"Bearer {anon_token}"})
    assert site_res.status_code == 200


# =====================================================================
# 5. Degraded-Mode Recovery Persists Machines and Tariffs
# =====================================================================

def test_degraded_mode_recovery_persists_machines_and_tariffs(auth_client, monkeypatch):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    user_token = make_user_token(user_id, "recovery_user@sunsync.ai")
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # Enable Supabase mode and trigger degraded mode
    monkeypatch.setattr(test_repo, "_explicit_mode", "supabase")
    monkeypatch.setattr(settings, "STORAGE_MODE", "supabase")
    test_repo._db_connected = False
    test_repo._db_degraded = True

    # User creates a site in degraded fallback memory
    create_res = client.post("/sites", headers=user_headers, json={"name": "Degraded Unit"})
    assert create_res.status_code == 200
    site_id = create_res.json()["id"]

    # Site is tracked as unsynced
    assert site_id in test_repo._unsynced_sites
    assert test_repo.is_durable is False

    # Simulate database restoration
    test_repo._db_connected = True
    rpc_calls = []

    def mock_reconcile_http(url, *args, **kwargs):
        url_str = str(url)
        rpc_calls.append(url_str)
        if "/rest/v1/sites?id=eq." in url_str:
            return httpx.Response(200, json=[], request=httpx.Request("GET", url))
        if "/rest/v1/sites" in url_str and kwargs.get("json"):
            return httpx.Response(201, json=[kwargs["json"]], request=httpx.Request("POST", url))
        if "/rest/v1/rpc/save_site_configuration" in url_str:
            payload = kwargs.get("json", {})
            assert payload["p_site_id"] == site_id
            assert len(payload["p_machines"]) == 7
            assert payload["p_tariff"] is not None
            return httpx.Response(200, json={"status": "ok"}, request=httpx.Request("POST", url))
        return httpx.Response(200, json=[], request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", mock_reconcile_http)
    monkeypatch.setattr(httpx, "post", mock_reconcile_http)

    res = test_repo.reconcile_unsynced_data()
    assert res["status"] == "success"
    assert site_id in res["synced_sites"]
    assert site_id not in test_repo._unsynced_sites
    assert test_repo._db_degraded is False

    # Verify both site insert and save_site_configuration RPC were called
    assert any("/rest/v1/sites" in call for call in rpc_calls)
    assert any("/rest/v1/rpc/save_site_configuration" in call for call in rpc_calls)


def test_failed_recovery_does_not_mark_data_synchronized(auth_client, monkeypatch):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    user_token = make_user_token(user_id, "fail_user@sunsync.ai")
    user_headers = {"Authorization": f"Bearer {user_token}"}

    monkeypatch.setattr(test_repo, "_explicit_mode", "supabase")
    monkeypatch.setattr(settings, "STORAGE_MODE", "supabase")
    test_repo._db_connected = False
    test_repo._db_degraded = True

    create_res = client.post("/sites", headers=user_headers, json={"name": "Failed Unit"})
    site_id = create_res.json()["id"]

    test_repo._db_connected = True

    def mock_failing_save_http(url, *args, **kwargs):
        url_str = str(url)
        if "/rest/v1/sites?id=eq." in url_str:
            return httpx.Response(200, json=[], request=httpx.Request("GET", url))
        if "/rest/v1/sites" in url_str:
            return httpx.Response(201, json=[kwargs.get("json", {})], request=httpx.Request("POST", url))
        if "/rest/v1/rpc/save_site_configuration" in url_str:
            # Simulate failure during configuration RPC
            return httpx.Response(500, text="Internal Server Error", request=httpx.Request("POST", url))
        return httpx.Response(200, json=[], request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", mock_failing_save_http)
    monkeypatch.setattr(httpx, "post", mock_failing_save_http)

    res = test_repo.reconcile_unsynced_data()
    assert res["status"] == "incomplete"
    assert site_id in test_repo._unsynced_sites
    assert test_repo._db_degraded is True
    assert site_id in res["errors"]


# =====================================================================
# 6. Site Ownership Isolation & IDOR Protection Between Registered Users
# =====================================================================

def test_site_ownership_isolation_between_registered_users(auth_client):
    client, test_repo = auth_client

    # User A
    user_a_id = str(uuid.uuid4())
    token_a = make_user_token(user_a_id, "user_a@sunsync.ai")
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # User B
    user_b_id = str(uuid.uuid4())
    token_b = make_user_token(user_b_id, "user_b@sunsync.ai")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A creates a site
    site_payload = {
        "name": "User A Precision Metals",
        "location": "Pune Industrial Area",
        "p_max_grid_kw": 45.0,
        "solar_capacity_kw": 12.0,
    }
    create_res = client.post("/sites", headers=headers_a, json=site_payload)
    assert create_res.status_code == 200, create_res.text
    site_a_id = create_res.json()["id"]

    # User A can access their site
    assert client.get(f"/sites/{site_a_id}", headers=headers_a).status_code == 200

    # User B attempts to access User A's site -> 404 Not Found (IDOR defense)
    assert client.get(f"/sites/{site_a_id}", headers=headers_b).status_code == 404
    assert client.get(f"/sites/{site_a_id}/config", headers=headers_b).status_code == 404

    # User B attempts to update User A's site -> 404 Not Found
    update_res = client.put(f"/sites/{site_a_id}", headers=headers_b, json={"name": "Hacked Name"})
    assert update_res.status_code == 404

    # Listing sites shows demo site + only the user's own sites
    list_a = client.get("/sites", headers=headers_a).json()
    site_ids_a = {s["id"] for s in list_a}
    assert DEMO_SITE_ID in site_ids_a
    assert site_a_id in site_ids_a

    list_b = client.get("/sites", headers=headers_b).json()
    site_ids_b = {s["id"] for s in list_b}
    assert DEMO_SITE_ID in site_ids_b
    assert site_a_id not in site_ids_b


# =====================================================================
# 7. Database Cleanup Safety Invariant: Registered Sites NEVER Purged
# =====================================================================

def test_anonymous_cleanup_never_purges_registered_user_sites(auth_client):
    _, test_repo = auth_client

    stale_date = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()

    # 1. Expired anonymous sandbox site
    anon_site_id = str(uuid.uuid4())
    test_repo._sites[anon_site_id] = {
        "id": anon_site_id,
        "name": "Stale Anonymous Visitor Site",
        "owner_session_id": str(uuid.uuid4()),
        "owner_user_id": None,
        "updated_at": stale_date,
        "created_at": stale_date,
    }

    # 2. Expired registered user site
    user_site_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    test_repo._sites[user_site_id] = {
        "id": user_site_id,
        "name": "Permanent Customer Factory",
        "owner_session_id": None,
        "owner_user_id": user_id,
        "updated_at": stale_date,
        "created_at": stale_date,
    }

    # Run cleanup
    purged = test_repo.cleanup_expired_sandboxes()
    assert purged == 1

    # Verify anonymous site was deleted
    assert anon_site_id not in test_repo._sites

    # Verify registered user site was PRESERVED
    assert user_site_id in test_repo._sites

    # Verify demo site was PRESERVED
    assert DEMO_SITE_ID in test_repo._sites


# =====================================================================
# 8. User Profile (/auth/me) and Logout
# =====================================================================

def test_auth_me_and_logout(auth_client):
    client, _ = auth_client
    user_id = str(uuid.uuid4())
    email = "engineer@sunshine.org"
    token = make_user_token(user_id, email)
    headers = {"Authorization": f"Bearer {token}"}

    me_resp = client.get("/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == user_id
    assert me_resp.json()["email"] == email

    logout_resp = client.post("/auth/logout", headers=headers)
    assert logout_resp.status_code == 200
    assert logout_resp.json()["status"] == "logged_out"


# =====================================================================
# 9. Existing Linked Site Recognition & Cross-Entity Authorization
# =====================================================================

@pytest.fixture
def linked_user_fixture(auth_client):
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    site_id = str(uuid.uuid4())
    test_repo._sites[site_id] = {
        "id": site_id,
        "name": "Customer Precision Factory",
        "location": "Bengaluru Industrial Corridor",
        "p_max_grid_kw": 30.0,
        "solar_capacity_kw": 8.0,
        "currency": "INR",
        "grid_emission_factor_kg_per_kwh": 0.8200,
        "version": 1,
        "owner_user_id": user_id,
        "owner_session_id": None,
    }
    test_repo._machines[site_id] = [m.model_copy() for m in test_repo._machines[DEMO_SITE_ID]]
    test_repo._tariffs[site_id] = test_repo._tariffs[DEMO_SITE_ID].model_copy()
    test_repo._solar_profiles[site_id] = {
        k: v.model_copy() for k, v in test_repo._solar_profiles[DEMO_SITE_ID].items()
    }
    test_repo._base_loads[site_id] = list(test_repo._base_loads[DEMO_SITE_ID])
    token = make_user_token(user_id, "customer_engineer@sunsync.ai")
    return client, test_repo, user_id, site_id, token


def test_existing_linked_site_recognition_and_dashboard_endpoints(linked_user_fixture):
    client, test_repo, user_id, site_id, token = linked_user_fixture
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Site lookup recognizes the existing site
    site_res = client.get(f"/sites/{site_id}", headers=headers)
    assert site_res.status_code == 200, site_res.text
    site_data = site_res.json()
    assert site_data["id"] == site_id

    # 2. Base load endpoint succeeds
    base_res = client.get(f"/sites/{site_id}/base-load", headers=headers)
    assert base_res.status_code == 200, base_res.text
    assert isinstance(base_res.json(), list)
    assert len(base_res.json()) == 96

    # 3. Machines, tariff, and solar endpoints succeed
    mach_res = client.get(f"/sites/{site_id}/machines", headers=headers)
    assert mach_res.status_code == 200
    assert len(mach_res.json()) > 0

    tariff_res = client.get(f"/sites/{site_id}/tariff", headers=headers)
    assert tariff_res.status_code == 200

    solar_res = client.get(f"/sites/{site_id}/solar", headers=headers)
    assert solar_res.status_code == 200

    # 4. Optimization endpoint succeeds for the existing site
    opt_res = client.post("/optimize", headers=headers, json={
        "site_id": site_id,
        "scenario": "sunny",
        "strategies": ["baseline", "cost_optimized"]
    })
    assert opt_res.status_code == 200, opt_res.text
    assert opt_res.json()["site_id"] == site_id

    # 5. List sites includes the existing site for this user
    list_res = client.get("/sites", headers=headers)
    assert list_res.status_code == 200
    ids = [s["id"] for s in list_res.json()]
    assert site_id in ids
    assert DEMO_SITE_ID in ids


def test_existing_linked_site_retrieved_via_supabase(auth_client, monkeypatch):
    """Verifies that an existing site owned in Supabase is retrieved and authorized."""
    client, test_repo = auth_client
    user_id = str(uuid.uuid4())
    site_id = str(uuid.uuid4())
    token = make_user_token(user_id, "supabase_user@sunsync.ai")
    headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setattr(test_repo, "_explicit_mode", "supabase")
    monkeypatch.setattr(settings, "STORAGE_MODE", "supabase")

    remote_site = {
        "id": site_id,
        "name": "Remote Supabase Customer Site",
        "location": "Bengaluru",
        "p_max_grid_kw": 25.0,
        "solar_capacity_kw": 5.0,
        "currency": "INR",
        "owner_user_id": user_id,
        "owner_session_id": None,
        "version": 1,
    }

    def mock_supabase_get(url, *args, **kwargs):
        url_str = str(url)
        if f"/rest/v1/sites?id=eq.{site_id}" in url_str:
            return httpx.Response(200, json=[remote_site], request=httpx.Request("GET", url))
        if "/rest/v1/sites?select=*" in url_str:
            return httpx.Response(200, json=[remote_site], request=httpx.Request("GET", url))
        return httpx.Response(200, json=[], request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", mock_supabase_get)

    site_res = client.get(f"/sites/{site_id}", headers=headers)
    assert site_res.status_code == 200
    assert site_res.json()["id"] == site_id
    assert site_res.json()["name"] == "Remote Supabase Customer Site"


def test_login_returns_existing_primary_site_id(linked_user_fixture, monkeypatch):
    client, test_repo, user_id, site_id, token = linked_user_fixture

    def mock_post(url, *args, **kwargs):
        if "/token?grant_type=password" in str(url):
            return httpx.Response(
                200,
                json={
                    "access_token": token,
                    "token_type": "bearer",
                    "expires_in": 3600,
                    "user": {"id": user_id, "email": "customer_engineer@sunsync.ai"},
                },
                request=httpx.Request("POST", url),
            )
        return httpx.Response(404, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", mock_post)

    resp = client.post("/auth/login", json={
        "email": "customer_engineer@sunsync.ai",
        "password": "Password123!",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["claimed_site_id"] == site_id


def test_cross_entity_access_rejection(linked_user_fixture):
    client, test_repo, user_id, site_id, token = linked_user_fixture

    # 1. Anonymous visitor cannot access authenticated user's existing site
    anon_resp = client.post("/auth/session")
    anon_token = anon_resp.json()["access_token"]
    anon_headers = {"Authorization": f"Bearer {anon_token}"}

    assert client.get(f"/sites/{site_id}", headers=anon_headers).status_code == 404
    assert client.get(f"/sites/{site_id}/base-load", headers=anon_headers).status_code == 404
    assert client.post("/optimize", headers=anon_headers, json={"site_id": site_id}).status_code == 404

    # 2. Different authenticated user cannot access this user's site
    other_user_id = str(uuid.uuid4())
    other_token = make_user_token(other_user_id, "other_user@sunsync.ai")
    other_headers = {"Authorization": f"Bearer {other_token}"}

    assert client.get(f"/sites/{site_id}", headers=other_headers).status_code == 404
    assert client.get(f"/sites/{site_id}/base-load", headers=other_headers).status_code == 404
    assert client.post("/optimize", headers=other_headers, json={"site_id": site_id}).status_code == 404

    # 3. Authenticated user cannot access anonymous visitor's sandbox
    anon_site_id = anon_resp.json()["site_id"]
    auth_headers = {"Authorization": f"Bearer {token}"}

    assert client.get(f"/sites/{anon_site_id}", headers=auth_headers).status_code == 404
    assert client.get(f"/sites/{anon_site_id}/base-load", headers=auth_headers).status_code == 404
    assert client.post("/optimize", headers=auth_headers, json={"site_id": anon_site_id}).status_code == 404

    # 4. Unknown site ID returns 404 and NEVER falls back to demo site
    random_site_id = str(uuid.uuid4())
    assert client.get(f"/sites/{random_site_id}", headers=auth_headers).status_code == 404
    assert client.get(f"/sites/{random_site_id}/base-load", headers=auth_headers).status_code == 404
    assert client.post("/optimize", headers=auth_headers, json={"site_id": random_site_id}).status_code == 404


def test_site_creation_sets_exact_ownership_columns(auth_client):
    client, test_repo = auth_client

    # A. Authenticated site creation
    user_id = str(uuid.uuid4())
    user_token = make_user_token(user_id, "creator@sunsync.ai")
    headers = {"Authorization": f"Bearer {user_token}"}

    create_res = client.post("/sites", headers=headers, json={"name": "Permanent Factory"})
    assert create_res.status_code == 200
    created_id = create_res.json()["id"]

    raw_user_site = test_repo._sites.get(created_id)
    assert raw_user_site is not None
    assert raw_user_site.get("owner_user_id") == user_id
    assert raw_user_site.get("owner_session_id") is None

    # B. Anonymous visitor sandbox creation
    anon_resp = client.post("/auth/session")
    anon_site_id = anon_resp.json()["site_id"]

    raw_anon_site = test_repo._sites.get(anon_site_id)
    assert raw_anon_site is not None
    assert raw_anon_site.get("owner_session_id") is not None
    assert raw_anon_site.get("owner_user_id") is None


def test_demo_site_access_rules(auth_client):
    client, _ = auth_client
    user_id = str(uuid.uuid4())
    auth_headers = {"Authorization": f"Bearer {make_user_token(user_id, 'user@sunsync.ai')}"}

    # Demo site is readable by authenticated user
    assert client.get(f"/sites/{DEMO_SITE_ID}", headers=auth_headers).status_code == 200
    assert client.get(f"/sites/{DEMO_SITE_ID}/base-load", headers=auth_headers).status_code == 200

    # Demo site is readable unauthenticated
    assert client.get(f"/sites/{DEMO_SITE_ID}").status_code == 200

    # Demo site is read-only (rejects writes with 403)
    put_res = client.put(f"/sites/{DEMO_SITE_ID}", headers=auth_headers, json={"name": "Hacked Demo"})
    assert put_res.status_code == 403


# =====================================================================
# 11. Authenticated Session Ping & Optimization Site Stability
# =====================================================================

def test_authenticated_user_session_ping_returns_primary_site(linked_user_fixture):
    client, test_repo, user_id, site_id, token = linked_user_fixture
    headers = {"Authorization": f"Bearer {token}"}

    site_count_before = len(test_repo._sites)

    # Calling /auth/session while authenticated returns user's primary site
    session_res = client.post("/auth/session", headers=headers)
    assert session_res.status_code == 200
    data = session_res.json()
    assert data["site_id"] == site_id
    assert data["user_id"] == user_id
    assert data["token_type"] == "bearer"

    # CRITICAL: No extra visitor sandbox site was created
    assert len(test_repo._sites) == site_count_before


def test_authenticated_user_optimization_uses_primary_site(linked_user_fixture):
    client, test_repo, user_id, site_id, token = linked_user_fixture
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Optimizing primary site succeeds
    opt_res = client.post("/optimize", headers=headers, json={"site_id": site_id})
    assert opt_res.status_code == 200, opt_res.text
    assert opt_res.json()["site_id"] == site_id

    # 2. Calling with an anonymous visitor site is rejected with 404
    anon_res = client.post("/auth/session")
    anon_site_id = anon_res.json()["site_id"]
    assert anon_site_id != site_id

    cross_res = client.post("/optimize", headers=headers, json={"site_id": anon_site_id})
    assert cross_res.status_code == 404


def test_anonymous_visitor_flow_creates_and_optimizes_own_site(auth_client):
    client, test_repo = auth_client

    # 1. Unauthenticated visitor creates session
    anon_res = client.post("/auth/session")
    assert anon_res.status_code == 200
    anon_data = anon_res.json()
    anon_token = anon_data["access_token"]
    anon_site_id = anon_data["site_id"]
    anon_headers = {"Authorization": f"Bearer {anon_token}"}

    raw_site = test_repo._sites.get(anon_site_id)
    assert raw_site is not None
    assert raw_site.get("owner_session_id") is not None
    assert raw_site.get("owner_user_id") is None

    # 2. Visitor can optimize their own workspace
    opt_res = client.post("/optimize", headers=anon_headers, json={"site_id": anon_site_id})
    assert opt_res.status_code == 200
    assert opt_res.json()["site_id"] == anon_site_id


def test_multiple_authenticated_users_maintain_independent_primary_sites(auth_client):
    client, test_repo = auth_client

    # User A
    user_a_id = str(uuid.uuid4())
    site_a_id = str(uuid.uuid4())
    token_a = make_user_token(user_a_id, "user_a@sunsync.ai")
    test_repo._sites[site_a_id] = {
        "id": site_a_id,
        "name": "Site A",
        "location": "Bengaluru",
        "p_max_grid_kw": 25.0,
        "solar_capacity_kw": 5.0,
        "currency": "INR",
        "grid_emission_factor_kg_per_kwh": 0.82,
        "version": 1,
        "owner_user_id": user_a_id,
        "owner_session_id": None,
    }
    test_repo._machines[site_a_id] = [m.model_copy() for m in test_repo._machines[DEMO_SITE_ID]]
    test_repo._tariffs[site_a_id] = test_repo._tariffs[DEMO_SITE_ID].model_copy()
    test_repo._solar_profiles[site_a_id] = {k: v.model_copy() for k, v in test_repo._solar_profiles[DEMO_SITE_ID].items()}
    test_repo._base_loads[site_a_id] = list(test_repo._base_loads[DEMO_SITE_ID])

    # User B
    user_b_id = str(uuid.uuid4())
    site_b_id = str(uuid.uuid4())
    token_b = make_user_token(user_b_id, "user_b@sunsync.ai")
    test_repo._sites[site_b_id] = {
        "id": site_b_id,
        "name": "Site B",
        "location": "Bengaluru",
        "p_max_grid_kw": 25.0,
        "solar_capacity_kw": 5.0,
        "currency": "INR",
        "grid_emission_factor_kg_per_kwh": 0.82,
        "version": 1,
        "owner_user_id": user_b_id,
        "owner_session_id": None,
    }
    test_repo._machines[site_b_id] = [m.model_copy() for m in test_repo._machines[DEMO_SITE_ID]]
    test_repo._tariffs[site_b_id] = test_repo._tariffs[DEMO_SITE_ID].model_copy()
    test_repo._solar_profiles[site_b_id] = {k: v.model_copy() for k, v in test_repo._solar_profiles[DEMO_SITE_ID].items()}
    test_repo._base_loads[site_b_id] = list(test_repo._base_loads[DEMO_SITE_ID])

    # Session ping returns exact primary site for each
    res_a = client.post("/auth/session", headers={"Authorization": f"Bearer {token_a}"})
    assert res_a.status_code == 200
    assert res_a.json()["site_id"] == site_a_id

    res_b = client.post("/auth/session", headers={"Authorization": f"Bearer {token_b}"})
    assert res_b.status_code == 200
    assert res_b.json()["site_id"] == site_b_id

    # Cross optimization fails closed with 404
    assert client.post("/optimize", headers={"Authorization": f"Bearer {token_a}"}, json={"site_id": site_b_id}).status_code == 404
    assert client.post("/optimize", headers={"Authorization": f"Bearer {token_b}"}, json={"site_id": site_a_id}).status_code == 404
