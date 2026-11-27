import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.core.db import DataRepository, repo


def test_health_endpoints_structure():
    client = TestClient(app)
    # Test GET /health/ready
    res_ready = client.get("/health/ready")
    assert res_ready.status_code == 200
    data_ready = res_ready.json()
    assert data_ready["status"] == "ready"
    assert "scipy_highs" in data_ready["solvers_available"]
    assert "ortools_cpsat" in data_ready["solvers_available"]
    assert "intervals_per_day" in data_ready

    # Test GET /health/database
    res_db = client.get("/health/database")
    assert res_db.status_code == 200
    data_db = res_db.json()
    assert "status" in data_db
    assert "connected" in data_db
    assert "storage_mode" in data_db

    # Test GET /health
    res_health = client.get("/health")
    assert res_health.status_code == 200
    data_health = res_health.json()
    assert data_health["status"] in ("healthy", "degraded")
    assert "storage_mode" in data_health
    assert "database_connected" in data_health


def test_degraded_mode_fallback_on_supabase_outage(monkeypatch):
    """When Supabase credentials are configured but the remote host is unreachable (paused / DNS error),
    the system must not crash visitors with 503; it must fall back to memory sandbox and report degraded status."""
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://paused-project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "mock-service-role-key-32-chars-long!")
    monkeypatch.setattr(settings, "SESSION_SIGNING_SECRET", "super-secret-session-signing-key-32-bytes-long!")

    def mock_httpx_fail(*args, **kwargs):
        raise httpx.ConnectError("getaddrinfo failed: host not found")

    monkeypatch.setattr(httpx, "get", mock_httpx_fail)
    monkeypatch.setattr(httpx, "post", mock_httpx_fail)
    monkeypatch.setattr(httpx, "patch", mock_httpx_fail)

    test_repo = DataRepository()
    monkeypatch.setattr("app.core.db.repo", test_repo)
    monkeypatch.setattr("app.routers.session.repo", test_repo)
    monkeypatch.setattr("app.routers.sites.repo", test_repo)
    monkeypatch.setattr("app.routers.optimize.repo", test_repo)
    monkeypatch.setattr("app.main.repo", test_repo)

    test_client = TestClient(app)

    # 1. Health should report degraded mode
    health_resp = test_client.get("/health")
    assert health_resp.status_code == 200
    health_data = health_resp.json()
    assert health_data["status"] == "degraded"
    assert health_data["degraded"] is True
    assert health_data["database_connected"] is False

    # 2. Database diagnostic health probe
    db_resp = test_client.get("/health/database")
    assert db_resp.status_code == 200
    assert db_resp.json()["status"] == "degraded"
    assert db_resp.json()["connected"] is False

    # 3. Anonymous session creation must succeed via degraded memory fallback
    session_resp = test_client.post("/auth/session")
    assert session_resp.status_code == 200, f"Session creation failed: {session_resp.text}"
    session_data = session_resp.json()
    assert "access_token" in session_data
    assert "site_id" in session_data
    token = session_data["access_token"]
    site_id = session_data["site_id"]

    # 4. Running optimization under visitor's sandbox must succeed
    opt_resp = test_client.post(
        "/optimize",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "site_id": site_id,
            "scenario": "sunny",
            "strategies": ["baseline", "solar_aware", "cost_optimized"]
        }
    )
    assert opt_resp.status_code == 200, f"Optimization failed: {opt_resp.text}"
    opt_data = opt_resp.json()
    assert opt_data["site_id"] == site_id
    assert "strategies" in opt_data
    assert "cost_optimized" in opt_data["strategies"]


def test_durable_status_during_fallback_writes(monkeypatch):
    """Ensure every API response reports durable=False whenever data is written to in-memory fallback,
    even if Supabase credentials are configured."""
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://mock-unreachable.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "mock-key-32-chars-long-abcdefgh")
    monkeypatch.setattr(settings, "SESSION_SIGNING_SECRET", "super-secret-session-signing-key-32-bytes-long!")

    def mock_fail(*args, **kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "get", mock_fail)
    monkeypatch.setattr(httpx, "post", mock_fail)
    monkeypatch.setattr(httpx, "patch", mock_fail)

    test_repo = DataRepository()
    monkeypatch.setattr("app.core.db.repo", test_repo)
    monkeypatch.setattr("app.routers.session.repo", test_repo)
    monkeypatch.setattr("app.routers.sites.repo", test_repo)
    monkeypatch.setattr("app.routers.optimize.repo", test_repo)
    monkeypatch.setattr("app.main.repo", test_repo)

    client = TestClient(app)

    # 1. Create a session and sandbox site during outage
    session_res = client.post("/auth/session")
    assert session_res.status_code == 200
    token = session_res.json()["access_token"]
    site_id = session_res.json()["site_id"]

    # 2. Site endpoint must report durable=False
    site_res = client.get(f"/sites/{site_id}", headers={"Authorization": f"Bearer {token}"})
    assert site_res.status_code == 200
    assert site_res.json()["durable"] is False
    assert site_res.json()["storage_mode"] == "fallback_memory"

    # 3. Site config endpoint must report durable=False
    config_res = client.get(f"/sites/{site_id}/config", headers={"Authorization": f"Bearer {token}"})
    assert config_res.status_code == 200
    assert config_res.json()["durable"] is False
    assert config_res.json()["storage_mode"] == "fallback_memory"

    # 4. Updating site config in degraded mode must return durable=False
    payload = config_res.json()
    update_res = client.put(
        f"/sites/{site_id}/config",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "site": {"name": "Updated Fallback Factory", "p_max_grid_kw": 30.0},
            "machines": payload["machines"],
            "tariff": payload["tariff"],
            "expected_version": payload["version"]
        }
    )
    assert update_res.status_code == 200
    assert update_res.json()["durable"] is False
    assert update_res.json()["storage_mode"] == "fallback_memory"

    # 5. Diagnostic and public health endpoints must report durable=False
    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["durable"] is False
    assert health_res.json()["degraded"] is True

    db_health = client.get("/health/database")
    assert db_health.status_code == 200
    assert db_health.json()["durable"] is False
    assert db_health.json()["status"] == "degraded"


def test_supabase_recovery_after_fallback_writes(monkeypatch):
    """When connectivity returns, check_database_connectivity must safely reconcile unsynced entities,
    promote them to durable Supabase storage, and then clear degraded mode."""
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://mock-recovering.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "mock-key-32-chars-long-abcdefgh")
    monkeypatch.setattr(settings, "SESSION_SIGNING_SECRET", "super-secret-session-signing-key-32-bytes-long!")

    is_online = False

    def mock_get(url, **kwargs):
        if not is_online:
            raise httpx.ConnectError("Host unreachable")
        if "sites?limit=1" in url:
            return httpx.Response(200, json=[{"id": "00000000-0000-0000-0000-000000000001"}])
        if "/sites?id=eq." in url:
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=[])

    def mock_post(url, **kwargs):
        if not is_online:
            raise httpx.ConnectError("Host unreachable")
        if "rpc/create_owned_site_with_limit" in url:
            return httpx.Response(200, json={"site": kwargs.get("json", {}).get("p_site_data", {})})
        if "rpc/save_site_configuration" in url:
            return httpx.Response(200, json={"status": "ok"})
        if "optimization_runs" in url:
            return httpx.Response(201, json={"status": "created"})
        return httpx.Response(201, json=[])

    monkeypatch.setattr(httpx, "get", mock_get)
    monkeypatch.setattr(httpx, "post", mock_post)

    test_repo = DataRepository()
    monkeypatch.setattr("app.core.db.repo", test_repo)
    monkeypatch.setattr("app.routers.session.repo", test_repo)
    monkeypatch.setattr("app.routers.sites.repo", test_repo)
    monkeypatch.setattr("app.routers.optimize.repo", test_repo)
    monkeypatch.setattr("app.main.repo", test_repo)

    client = TestClient(app)

    # 1. Start in degraded mode: write site and run optimization
    session_res = client.post("/auth/session")
    assert session_res.status_code == 200
    token = session_res.json()["access_token"]
    site_id = session_res.json()["site_id"]

    opt_res = client.post(
        "/optimize",
        headers={"Authorization": f"Bearer {token}"},
        json={"site_id": site_id, "scenario": "sunny", "strategies": ["baseline", "cost_optimized"]}
    )
    assert opt_res.status_code == 200

    assert test_repo.has_unsynced_data is True
    assert site_id in test_repo._unsynced_sites
    assert len(test_repo._unsynced_runs) == 1
    assert test_repo.is_durable is False

    # 2. Connectivity restored: ping succeeds and reconciliation runs
    is_online = True
    diag = test_repo.check_database_connectivity(force=True)

    assert diag["connected"] is True
    assert diag["degraded"] is False
    assert diag["durable"] is True
    assert test_repo.has_unsynced_data is False
    assert test_repo.is_durable is True

    # 3. Endpoints now report durable=True
    health = client.get("/health").json()
    assert health["status"] == "healthy"
    assert health["durable"] is True
    assert health["degraded"] is False

    site_info = client.get(f"/sites/{site_id}", headers={"Authorization": f"Bearer {token}"}).json()
    assert site_info["durable"] is True


def test_prevention_of_silent_data_loss_and_no_premature_clearance(monkeypatch):
    """A ping succeeding must NOT clear degraded mode if unsynced entities fail to reconcile.
    In-memory data must never be discarded or overwritten."""
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://mock-partial.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "mock-key-32-chars-long-abcdefgh")
    monkeypatch.setattr(settings, "SESSION_SIGNING_SECRET", "super-secret-session-signing-key-32-bytes-long!")

    def mock_get(url, **kwargs):
        # Ping succeeds!
        if "sites?limit=1" in url:
            return httpx.Response(200, json=[{"id": "00000000-0000-0000-0000-000000000001"}])
        raise httpx.ConnectError("Remote RPC endpoint down")

    def mock_post(url, **kwargs):
        # Reconciliation write fails with 500 error!
        return httpx.Response(500, text="Internal Server Error on remote DB")

    monkeypatch.setattr(httpx, "get", mock_get)
    monkeypatch.setattr(httpx, "post", mock_post)

    test_repo = DataRepository()
    monkeypatch.setattr("app.core.db.repo", test_repo)
    monkeypatch.setattr("app.routers.session.repo", test_repo)
    monkeypatch.setattr("app.routers.sites.repo", test_repo)
    monkeypatch.setattr("app.routers.optimize.repo", test_repo)
    monkeypatch.setattr("app.main.repo", test_repo)

    # Manually populate unsynced in-memory site and run
    site_id = "test-sandbox-site-001"
    test_repo._sites[site_id] = {
        "id": site_id,
        "name": "Valuable Production Data Created In Outage",
        "owner_session_id": "session-123",
        "version": 1
    }
    test_repo._unsynced_sites.add(site_id)
    test_repo._db_degraded = True
    test_repo._db_connected = False

    # Run check_database_connectivity (ping succeeds, but sync post returns 500)
    diag = test_repo.check_database_connectivity(force=True)

    # Must NOT clear degraded mode!
    assert test_repo._db_degraded is True
    assert diag["degraded"] is True
    assert diag["durable"] is False
    assert test_repo.is_durable is False
    assert test_repo.has_unsynced_data is True

    # In-memory site must be preserved intact!
    assert site_id in test_repo._sites
    assert test_repo.get_site(site_id)["name"] == "Valuable Production Data Created In Outage"


def test_conflict_handling_requires_manual_recovery(monkeypatch):
    """When remote Supabase version is newer than local version, reconciliation must NOT overwrite remote
    data and must keep degraded mode with actionable conflict reporting."""
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://mock-conflict.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "mock-key-32-chars-long-abcdefgh")
    monkeypatch.setattr(settings, "SESSION_SIGNING_SECRET", "super-secret-session-signing-key-32-bytes-long!")

    site_id = "conflicted-site-001"

    def mock_get(url, **kwargs):
        if "sites?limit=1" in url:
            return httpx.Response(200, json=[{"id": site_id}])
        if f"sites?id=eq.{site_id}" in url:
            # Remote version is 5, but local is version 2!
            return httpx.Response(200, json=[{"id": site_id, "version": 5, "name": "Remote Server Version 5"}])
        return httpx.Response(200, json=[])

    def mock_post(url, **kwargs):
        return httpx.Response(200, json={"status": "ok"})

    monkeypatch.setattr(httpx, "get", mock_get)
    monkeypatch.setattr(httpx, "post", mock_post)

    test_repo = DataRepository()
    monkeypatch.setattr("app.core.db.repo", test_repo)
    monkeypatch.setattr("app.main.repo", test_repo)

    test_repo._sites[site_id] = {
        "id": site_id,
        "name": "Local Version 2",
        "version": 2
    }
    test_repo._unsynced_sites.add(site_id)
    test_repo._db_degraded = True
    test_repo._db_connected = True

    # Run reconciliation
    res = test_repo.reconcile_unsynced_data()

    assert res["status"] == "incomplete"
    assert site_id in res["conflicts"]
    assert "Manual reconciliation required" in res["conflicts"][site_id]
    assert test_repo._db_degraded is True
    assert test_repo.is_durable is False
    assert test_repo.is_site_durable(site_id) is False

    client = TestClient(app)
    health = client.get("/health").json()
    assert health["status"] == "degraded"
    assert health["durable"] is False
    assert "conflict" in health["warning"].lower()
