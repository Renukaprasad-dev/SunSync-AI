# SunSync AI — REST API Documentation & Integration Specification

**Protocol:** HTTPS / JSON  
**Base URL (Production):** `https://sunsync-backend.vercel.app`  
**Base URL (Local):** `http://localhost:8000`  
**Authentication:** Anonymous Bearer JWT Token (`Authorization: Bearer <token>`)  

---

## 1. System Health & Diagnostic Endpoints

### 1.1 `GET /health`
Returns high-level application health and degraded storage mode status.
- **Access:** Public (No authorization required)
- **Response (200 OK — Healthy):**
```json
{
  "status": "healthy",
  "service": "SunSync AI API",
  "version": "1.0.0",
  "intervals_per_day": 96,
  "interval_minutes": 15,
  "storage_mode": "supabase",
  "durable": true,
  "supabase_configured": true,
  "database_connected": true,
  "database_latency_ms": 142.5,
  "degraded": false,
  "warning": null
}
```
- **Response (200 OK — Degraded Mode during Supabase Outage):**
```json
{
  "status": "degraded",
  "service": "SunSync AI API",
  "version": "1.0.0",
  "intervals_per_day": 96,
  "interval_minutes": 15,
  "storage_mode": "fallback_memory",
  "durable": false,
  "supabase_configured": true,
  "database_connected": false,
  "database_latency_ms": 1502.1,
  "degraded": true,
  "warning": "Database service is currently unreachable; operating in resilient fallback memory mode. Optimization, simulation, forecasting, and bill reality check features remain fully operational."
}
```

### 1.2 `GET /health/ready`
Kubernetes/Serverless readiness probe validating solver and model availability.
- **Response (200 OK):**
```json
{
  "status": "ready",
  "service": "SunSync AI API",
  "version": "1.0.0",
  "solvers_available": ["scipy_highs", "ortools_cpsat"],
  "forecast_engine": "xgb_compact_open_meteo",
  "intervals_per_day": 96
}
```

### 1.3 `GET /health/database`
Low-level database diagnostic probe testing remote latency and connection state.
- **Response (200 OK):**
```json
{
  "status": "connected",
  "configured": true,
  "connected": true,
  "storage_mode": "supabase",
  "durable": true,
  "latency_ms": 86.4,
  "error": null
}
```

---

## 2. Anonymous Workspace & Session Management

### 2.1 `POST /auth/session`
Initializes a private sandboxed workspace cloned from the Peenya industrial demo site.
- **Rate Limit:** 30 requests/minute per client IP
- **Response (200 OK):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_at": 1732585200,
  "site_id": "c1f7b029-45e8-466d-8869-d419b4e7df99"
}
```

---

## 3. Production Scheduling & Optimization

### 3.1 `POST /optimize`
Executes multi-strategy MILP optimization for a configured site.
- **Header:** `Authorization: Bearer <token>`
- **Request Body:**
```json
{
  "site_id": "c1f7b029-45e8-466d-8869-d419b4e7df99",
  "scenario": "sunny",
  "strategies": ["baseline", "solar_aware", "cost_optimized"]
}
```
- **Response (200 OK):**
```json
{
  "site_id": "c1f7b029-45e8-466d-8869-d419b4e7df99",
  "scenario": "sunny",
  "timestamp": "2026-11-24T18:15:00Z",
  "run_id": "run-4a92e105",
  "strategies": {
    "cost_optimized": {
      "strategy_name": "cost_optimized",
      "display_title": "Cost Optimized (TOU + Demand Arbitrage)",
      "status": "OPTIMAL",
      "solver_duration_ms": 84.5,
      "machine_schedules": [
        {
          "machine_id": "m-cnc-1",
          "machine_name": "CNC Milling Center",
          "start_slot": 44,
          "end_slot": 60,
          "start_time_str": "11:00",
          "end_time_str": "15:00",
          "power_kw": 4.0,
          "duration_hours": 4.0,
          "energy_kwh": 16.0,
          "flexible": true,
          "reason": "Shifted from 08:00 to 11:00: absorbs 4.8 kW peak rooftop solar and avoids peak tariff slots."
        }
      ],
      "kpis": {
        "daily_cost_rs": 942.50,
        "peak_grid_demand_kw": 18.2,
        "solar_energy_used_kwh": 28.5,
        "grid_energy_imported_kwh": 112.0,
        "total_factory_energy_kwh": 140.5,
        "solar_self_consumption_pct": 95.0,
        "solar_coverage_pct": 20.3,
        "deadline_violations": 0,
        "estimated_co2_kg": 91.8,
        "avoided_co2_kg": 23.4
      },
      "verifier_passed": true
    }
  },
  "recommendations": [
    "Peak Demand Optimization: Grid peak reduced from 24.0 kW to 18.2 kW (25.0 kW limit; 27.2% safety buffer).",
    "Solar Self-Consumption: Absorption boosted from 12.0 kWh to 28.5 kWh (+16.5 kWh on-site utilization).",
    "Economic Arbitrage: Daily electricity expense reduced by Rs 245.50 (20.7%), equivalent to ~Rs 6,383/month in avoided utility billing.",
    "Decarbonization Impact: Mitigates 23.4 kg CO2/day (~608 kg CO2/month) by replacing grid electricity with on-site solar generation."
  ]
}
```

---

## 4. What-If Simulator & Utility Bill Check

### 4.1 `POST /scenarios/simulate`
Executes transient What-If simulations in complete memory isolation without mutating database records.

### 4.2 `POST /billing/reality-check`
Compares real monthly utility electricity bills against scaled baseline models to diagnose unmodeled auxiliary loads and demand spikes.
- **Request Body:**
```json
{
  "operating_days": 26,
  "real_energy_kwh": 2480,
  "real_energy_charge_rs": 18200,
  "real_demand_kw": 20.5,
  "real_demand_charge_rs": 410
}
```

### 4.3 `GET /forecast`
Returns 96-interval XGBoost solar irradiance and industrial baseline load predictions.
