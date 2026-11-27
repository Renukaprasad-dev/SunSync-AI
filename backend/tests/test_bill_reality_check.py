import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.core.db import repo
from tests.test_user_auth import make_user_token, TEST_JWT_SECRET, DEMO_SITE_ID

client = TestClient(app)

def test_bill_reality_check_success():
    payload = {
        "site_id": "00000000-0000-0000-0000-000000000001",
        "operating_days": 26,
        "real_energy_kwh": 2500.0,
        "real_energy_charge_rs": 18500.0,
        "real_demand_kw": 19.5,
        "real_demand_charge_rs": 390.0
    }
    resp = client.post("/billing/reality-check", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["operating_days"] == 26
    assert data["real_total_bill_rs"] == 18890.0
    assert data["model_baseline_total_bill_rs"] > 0
    assert "metrics" in data
    assert "energy_kwh" in data["metrics"]
    assert "peak_demand_kw" in data["metrics"]
    assert len(data["likely_causes"]) >= 2
    assert "sanity_status" in data
    assert "sanity check" in data["disclaimer"].lower()

def test_bill_reality_check_discrepancy_diagnosis():
    # Massive surge in real demand (45 kW vs 18.5 kW baseline)
    payload = {
        "site_id": "00000000-0000-0000-0000-000000000001",
        "operating_days": 26,
        "real_energy_kwh": 5000.0,
        "real_energy_charge_rs": 45000.0,
        "real_demand_kw": 45.0,
        "real_demand_charge_rs": 900.0
    }
    resp = client.post("/billing/reality-check", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["sanity_status"] == "HIGH_DISCREPANCY"
    # Check that inrush / auxiliary loads are suggested in likely causes
    causes_text = " ".join(data["likely_causes"]).lower()
    assert "inrush" in causes_text or "auxiliary" in causes_text
    assert "overtime" in causes_text or "leak" in causes_text

def test_bill_reality_check_validation_errors():
    # Negative energy
    resp1 = client.post("/billing/reality-check", json={
        "operating_days": 26,
        "real_energy_kwh": -100.0,
        "real_energy_charge_rs": 1000.0,
        "real_demand_kw": 20.0,
        "real_demand_charge_rs": 400.0
    })
    assert resp1.status_code == 422

    # Negative demand
    resp2 = client.post("/billing/reality-check", json={
        "operating_days": 26,
        "real_energy_kwh": 1000.0,
        "real_energy_charge_rs": 1000.0,
        "real_demand_kw": -5.0,
        "real_demand_charge_rs": 400.0
    })
    assert resp2.status_code == 422

    # Operating days > 31
    resp3 = client.post("/billing/reality-check", json={
        "operating_days": 40,
        "real_energy_kwh": 1000.0,
        "real_energy_charge_rs": 1000.0,
        "real_demand_kw": 20.0,
        "real_demand_charge_rs": 400.0
    })
    assert resp3.status_code == 422


def test_bill_reality_check_authenticated_user_success(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", TEST_JWT_SECRET)
    user_id = str(uuid.uuid4())
    site_id = str(uuid.uuid4())
    token = make_user_token(user_id, "bill_tester@sunsync.ai")

    repo._sites[site_id] = {
        "id": site_id,
        "name": "User Bill Site",
        "location": "Bengaluru",
        "p_max_grid_kw": 25.0,
        "solar_capacity_kw": 5.0,
        "currency": "INR",
        "grid_emission_factor_kg_per_kwh": 0.82,
        "version": 1,
        "owner_user_id": user_id,
        "owner_session_id": None,
    }
    repo._machines[site_id] = [m.model_copy() for m in repo._machines[DEMO_SITE_ID]]
    repo._tariffs[site_id] = repo._tariffs[DEMO_SITE_ID].model_copy()
    repo._solar_profiles[site_id] = {k: v.model_copy() for k, v in repo._solar_profiles[DEMO_SITE_ID].items()}
    repo._base_loads[site_id] = list(repo._base_loads[DEMO_SITE_ID])

    resp = client.post(
        "/billing/reality-check",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "site_id": site_id,
            "operating_days": 26,
            "real_energy_kwh": 2500.0,
            "real_energy_charge_rs": 18500.0,
            "real_demand_kw": 19.5,
            "real_demand_charge_rs": 390.0,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["sanity_status"] == "EXCELLENT_ALIGNMENT"
    assert "metrics" in data


def test_bill_reality_check_anonymous_session_success():
    # Anonymous visitor creates session and optimizes/checks their own sandbox
    anon_resp = client.post("/auth/session")
    assert anon_resp.status_code == 200
    anon_token = anon_resp.json()["access_token"]
    anon_site_id = anon_resp.json()["site_id"]

    resp = client.post(
        "/billing/reality-check",
        headers={"Authorization": f"Bearer {anon_token}"},
        json={
            "site_id": anon_site_id,
            "operating_days": 26,
            "real_energy_kwh": 2500.0,
            "real_energy_charge_rs": 18500.0,
            "real_demand_kw": 19.5,
            "real_demand_charge_rs": 390.0,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["sanity_status"] == "EXCELLENT_ALIGNMENT"


def test_bill_reality_check_cross_user_rejection(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_JWT_SECRET", TEST_JWT_SECRET)
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())
    site_a = str(uuid.uuid4())
    token_b = make_user_token(user_b, "intruder@sunsync.ai")

    repo._sites[site_a] = {
        "id": site_a,
        "name": "Site A",
        "owner_user_id": user_a,
        "owner_session_id": None,
    }

    resp = client.post(
        "/billing/reality-check",
        headers={"Authorization": f"Bearer {token_b}"},
        json={
            "site_id": site_a,
            "operating_days": 26,
            "real_energy_kwh": 2500.0,
            "real_energy_charge_rs": 18500.0,
            "real_demand_kw": 19.5,
            "real_demand_charge_rs": 390.0,
        },
    )
    assert resp.status_code == 404
    assert "Site not found" in resp.json()["detail"]
