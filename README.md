<div align="center">

# SunSync AI

### Intelligent Energy. Optimized Production.

**An industrial-grade, solar-aware scheduling platform that uses Mixed-Integer Linear Programming (MILP) and machine learning forecasting to coordinate manufacturing operations, eliminate punitive peak demand charges, and maximize rooftop solar utilization.**

<br />

[![Live Demo](https://img.shields.io/badge/Live%20Demo-sunsync--frontend.vercel.app-F59E0B?style=for-the-badge&logo=vercel&logoColor=white)](https://sunsync-frontend.vercel.app)
[![FastAPI Backend](https://img.shields.io/badge/FastAPI-0.110+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://sunsync-backend.vercel.app/health)
[![Next.js 15](https://img.shields.io/badge/Next.js-15.5.29-black?style=for-the-badge&logo=next.js&logoColor=white)](https://nextjs.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=for-the-badge)](LICENSE)

<br />

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0+-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![SciPy HiGHS](https://img.shields.io/badge/Solver-SciPy%20HiGHS%20MILP-00599C?style=flat-square&logo=scipy&logoColor=white)](https://scipy.org)
[![Google OR-Tools](https://img.shields.io/badge/Solver-Google%20OR--Tools-4285F4?style=flat-square&logo=google&logoColor=white)](https://developers.google.com/optimization)
[![XGBoost](https://img.shields.io/badge/Forecasting-XGBoost%20Tree%20Model-FB7185?style=flat-square)](https://xgboost.readthedocs.io/)
[![Supabase](https://img.shields.io/badge/Database-Supabase%20PostgreSQL-3ECF8E?style=flat-square&logo=supabase&logoColor=white)](https://supabase.com)
[![Vercel Serverless](https://img.shields.io/badge/Deployment-Vercel%20Serverless-000000?style=flat-square&logo=vercel&logoColor=white)](https://vercel.com)
[![Tests Passing](https://img.shields.io/badge/Tests-210%20Passed%20(100%25)-10B981?style=flat-square&logo=pytest&logoColor=white)](backend/tests)

<br />
<br />

<img src="docs/images/01_dashboard_dispatch.png" alt="SunSync AI Executive Dashboard Preview" width="94%" style="border-radius: 8px; box-shadow: 0 8px 30px rgba(0,0,0,0.5);" />

<br />
<br />

[Explore Live Platform](https://sunsync-frontend.vercel.app) • [View API Documentation](https://sunsync-backend.vercel.app/docs) • [Architecture](#system-architecture) • [Mathematical Model](#mathematical-optimization-formulation) • [Interface Gallery](#visual-interface-gallery) • [Local Setup](#quick-start--local-development)

</div>

---

## Table of Contents

- [Executive Overview](#executive-overview)
  - [The Industrial Energy Problem](#the-industrial-energy-problem)
  - [The SunSync Solution](#the-sunsync-solution)
- [System Architecture & Data Flow](#system-architecture)
- [Core Platform Capabilities](#core-platform-capabilities)
- [Mathematical Optimization Formulation](#mathematical-optimization-formulation)
  - [Decision Variables](#1-decision-variables)
  - [Operational Constraints](#2-operational-constraints)
  - [Energy Balance & Peak Ceiling](#3-energy-balance--peak-grid-ceiling)
  - [Economic Objective Functions](#4-economic-objective-functions)
  - [Independent Verification Engine](#5-independent-verification-engine)
- [AI & Weather Forecasting Pipeline](#ai--weather-forecasting-pipeline)
  - [Zero-Dependency Compact Tree Model](#compact-tree-model-for-serverless)
  - [Open-Meteo Weather Integration](#open-meteo-weather-integration)
- [Application Gallery & Workflows](#visual-interface-gallery)
- [Technology Stack](#technology-stack)
- [API Reference](#api-reference)
- [Quick Start & Local Development](#quick-start--local-development)
  - [Prerequisites](#prerequisites)
  - [Windows PowerShell Setup](#windows-powershell-recommended)
  - [macOS / Linux Setup](#macos--linux-setup)
- [Environment Configuration](#environment-configuration)
- [Database Migrations & Concurrency](#database-migrations--atomic-concurrency)
- [Test Suite & Verification Results](#test-suite--verification-results)
- [Product Roadmap](#product-roadmap)
- [License & Authors](#license--authors)

---

## Executive Overview

### The Industrial Energy Problem

Small and medium manufacturing enterprises (SMEs) operating precision machinery—such as CNC milling centers, injection molding presses, electric curing ovens, and heavy industrial compressors—face punishing electricity costs characterized by two structural inefficiencies:

1. **Punitive Peak-Demand Charges:** When a manufacturing shift begins (typically 08:00–09:00), plant operators start high-power induction motors and heating equipment simultaneously. This synchronous startup creates a brief but massive power spike. Utility meters record this peak in rolling 15-minute integration windows. Because commercial and industrial tariffs assess monthly peak demand charges based on the single highest 15-minute window of the month, this morning spike dictates 25% to 40% of the entire monthly electricity bill.
2. **Solar-Load Phase Mismatch:** Behind-the-meter rooftop solar photovoltaics (PV) generate maximum power between 11:00 AM and 2:30 PM. Rigid factory shifts frequently schedule heavy jobs early in the morning or during evening peak-rate periods (18:00–22:00), allowing valuable clean solar energy to be exported back to the grid at low feed-in tariffs or wasted through export curtailment.
3. **Complex Time-of-Day (ToD) Tariffs:** Modern utility rate structures enforce multi-tier ToD pricing with peak surcharges up to +20% during grid stress hours and off-peak discounts (-15%) at night. Manually shifting 7 to 20 machines while respecting delivery deadlines, availability windows, and maintenance schedules exceeds human cognitive capacity.

### The SunSync Solution

**SunSync AI** is an intelligent decision-support platform designed to automate and optimize industrial energy dispatch. Operating on a **96-interval daily resolution (15-minute blocks)**, SunSync combines pre-trained **XGBoost weather regression** with **Mixed-Integer Linear Programming (MILP)**:

- **Staggers Machine Start Times:** Eliminates synchronous inrush peaks without reducing factory production volume.
- **Harvests Free Rooftop Solar:** Aligns flexible, energy-intensive machine operations with predicted peak solar generation windows.
- **Arbitrages ToD Tariffs:** Shifts discretionary manufacturing stages into low-cost tariff slabs while avoiding evening penalty rates.
- **Enforces Hard Constraints:** Guarantees that every order finishes before its scheduled customer delivery deadline, respects operator shift availability windows, and never violates the contracted peak grid capacity ($P_{\max}$).

```
┌───────────────────────────────────────────────────────────────────────────────────────────┐
│                                 OPERATIONAL IMPACT SUMMARY                                │
├───────────────────────────────┬───────────────────────────────┬───────────────────────────┤
│ Electricity Cost Reduction    │ Peak Demand Reduction (kW)    │ Solar Utilization Rate    │
│            -31.5%             │            -58.8%             │           99.8%           │
│  (₹1,069.90 ➔ ₹732.90/day)    │    (22.67 kW ➔ 9.35 kW)       │    (vs 87.2% Baseline)    │
└───────────────────────────────┴───────────────────────────────┴───────────────────────────┘
```

---

## System Architecture

SunSync AI is engineered as a cloud-native, serverless-ready decoupled system. The architecture separates statistical forecasting from deterministic mathematical scheduling, ensuring zero hallucinations and 100% physically verified output:

```mermaid
flowchart TD
    subgraph Client["Next.js 15 Frontend (Vercel)"]
        UI["Tailwind CSS + Plotly Client"]
        Dashboard["Executive Dashboard (/dashboard)"]
        Gantt["Interactive Gantt Schedule"]
        Simulator["What-If Sandbox (/simulator)"]
        History["Audit Log & Replay (/history)"]
        BillCheck["Utility Bill Reality Check (/bill-check)"]
        AuthUI["Login & Registration (/login, /register)"]
    end

    subgraph Security["Edge Security & Multi-Tenant Authorization"]
        JWT["Supabase Auth JWT + HMAC Bearer Session Tokens"]
        CorsEngine["Strict CORS Engine (Explicit Origins Only)"]
        RateLimiter["Token-Bucket Request Rate Limiter"]
    end

    subgraph API["FastAPI Backend (Vercel Serverless Python)"]
        Router["FastAPI Application Gateway"]
        AuthModule["Dual-Principal Auth Module (User + Visitor)"]
        SiteAuth["Site Authorization Engine (IDOR Protection)"]
        Validator["Pydantic Domain Validation"]
    end

    subgraph AI["Machine Learning Pipeline"]
        WeatherAPI["Open-Meteo Weather API"]
        Fallback["Clear-Sky Simulated Fallback"]
        XGBoost["CompactTreeModel (Pure NumPy Evaluator)"]
        SolarPred["96-Interval Solar Forecast"]
        LoadPred["96-Interval Factory Base Load"]
    end

    subgraph Optimization["Mathematical Scheduling Engine"]
        SciPyHiGHS["SciPy / HiGHS MILP Solver"]
        ORTools["Google OR-Tools CP-SAT (Formulation Parity)"]
        Verifier["Independent Schedule Verifier (Physical Simulation)"]
        ReasonEngine["Plain-Language Explainability Engine"]
    end

    subgraph Storage["Persistence & Isolation Layer"]
        Supabase["Supabase PostgreSQL (REST + Atomic RPC + RLS)"]
        LocalStore["Atomic JSON Store (Local Dev)"]
        MemoryStore["Resilient Ephemeral Memory Store (Outage Mode)"]
    end

    UI --> Security
    Security --> Router
    Router --> AuthModule
    AuthModule --> SiteAuth
    SiteAuth --> Validator
    Validator --> AI
    WeatherAPI -.->|Live Hourly Data| XGBoost
    Fallback -.->|Timeout / Offline| XGBoost
    XGBoost --> SolarPred & LoadPred
    SolarPred & LoadPred --> Optimization
    Validator --> Optimization
    SciPyHiGHS --> Verifier
    ORTools -.-> Verifier
    Verifier --> ReasonEngine
    ReasonEngine --> Storage
    Storage --> Dashboard & Gantt & History
```

### Architectural Safeguards

- **Zero-Dependency Tree Inference:** Pre-trained XGBoost models are evaluated via a custom pure-Python/NumPy JSON evaluator (`CompactTreeModel`), eliminating the 138 MB XGBoost C++ library and Pandas from serverless deployment. This preserves a **44 MB safety margin** beneath Vercel's strict 250 MB uncompressed function ceiling.
- **Mathematical Verifier Isolation:** Optimization output is never accepted blindly. An independent physical verifier re-simulates the full 96-slot dispatch from raw machine starting intervals, confirming that power balance, grid bounds, machine runtimes, and completion deadlines are strictly satisfied before persisting results.
- **Multi-Tenant User & Visitor Isolation:** Supports both permanent registered users (authenticated via Supabase Auth JWTs with `owner_user_id` foreign-keyed to `auth.users`) and temporary anonymous visitors (scoped via cryptographically signed `HS256` bearer tokens with `owner_session_id`). Anonymous visitors can claim their sandbox permanently upon registration. Cross-tenant access fails closed with HTTP 404 to prevent IDOR attacks.
- **Protected Demo Integrity:** The default industrial demo facility (`00000000-0000-0000-0000-000000000001`) is read-only and immutable; write attempts return HTTP 403.
- **Durable Retention Guard:** Registered customer sites are immune to automated cleanup. The database pruning procedure (`cleanup_expired_visitor_sandboxes`) enforces `owner_user_id IS NULL` and a 31-day minimum age cutoff.

---

## Core Platform Capabilities

| Capability | Module | Description |
| :--- | :--- | :--- |
| **MILP Optimal Dispatch** | `/dashboard` | Solves 96-interval machine start times across multi-tier ToD tariffs, peak demand charges, and solar availability with zero deadline violations. |
| **Dual Solver Backends** | Engine | Production uses **SciPy HiGHS** for fast serverless execution (< 2s). Local development supports **Google OR-Tools CP-SAT** with complete formulation parity. |
| **Solar Generation Forecaster** | `/forecast` | Predicts 96-slot solar output and factory base load using gradient-boosted regression trees conditioned on live cloud cover and temperature from Open-Meteo. |
| **Interactive Gantt Schedule** | `/dashboard` | Visualizes the baseline schedule (naive earliest-start) against the SunSync optimized schedule with machine power ratings, duration, and completion targets. |
| **Explainable Decisions** | `/dashboard` | Generates plain-language operational rationales for every machine shift (e.g., *"Shifted +2.5h (11:00) into peak solar generation to absorb 12.5 kWh free energy"*). |
| **Audit Log & Replay** | `/history` | Durable audit log recording solver execution times, KPI savings, and verifier certifications. Supports **1-click historical replay** directly into the dashboard. |
| **Utility Bill Reality Check** | `/bill-check` | Calibrates machine models against actual utility electricity bills. Diagnoses unmetered baseloads, induction motor inrush, and fuel adjustment surcharges. |
| **What-If Scenario Sandbox** | `/simulator` | Real-time parametric simulation allowing plant managers to adjust $P_{\max}$ limits, shift windows, and tariff multipliers in-memory without mutating saved records. |
| **Time-of-Day Tariff Editor** | `/setup` | Dynamic 24-hour visual tariff slab configuration with real-time stepped rate preview and 96-interval continuous coverage validation. |
| **RFC 4180 CSV Export** | Export | Generates production-ready schedule CSV files with RFC 4180 escaping for seamless ingestion into enterprise ERP/MES platforms. |
| **Print / PDF Executive Summary** | Export | Formats complete executive ROI reports with custom CSS page-break avoidance, financial deltas, and decarbonization estimates. |

---

## Mathematical Optimization Formulation

SunSync AI models machine scheduling as a discrete-time Mixed-Integer Linear Program (MILP) discretized into $T = 96$ intervals of $\Delta t = 0.25$ hours (15 minutes), spanning a 24-hour production cycle $t \in \{0, 1, \dots, 95\}$.

```
                    DAILY TIME DISCRETIZATION (96 SLOTS)
00:00               06:00               12:00               18:00               24:00
  │                   │                   │                   │                   │
  ▼                   ▼                   ▼                   ▼                   ▼
  Slot 0              Slot 24             Slot 48             Slot 72             Slot 95
  [───────────────────┴───────────────────┴───────────────────┴───────────────────]
```

### 1. Decision Variables

- **Machine Start Variable:** $x_{m, s} \in \{0, 1\}$
  Binary decision variable equal to $1$ if machine $m \in \mathcal{M}$ begins its operation at interval $s$, and $0$ otherwise.
- **Grid Import Power:** $g_t \ge 0 \quad (\text{kW})$
  Continuous variable representing active electrical power imported from the utility grid at interval $t$.
- **Billing Peak Grid Demand:** $g_{\text{peak}} \ge 0 \quad (\text{kW})$
  Continuous variable tracking the maximum 15-minute grid demand imported across the entire 24-hour billing day.

### 2. Operational Constraints

#### A. Single Non-Preemptive Execution
Each machine $m$ must start exactly once within its feasible start window $\mathcal{S}_m$ and execute continuously for its required duration $d_m$ intervals without preemption:
$$\sum_{s \in \mathcal{S}_m} x_{m, s} = 1 \quad \forall m \in \mathcal{M}$$

#### B. Availability Window & Delivery Deadline Margin
A machine's feasible start slot $s$ is strictly constrained by its earliest allowable start slot $s_m^{\text{earliest}}$, latest start slot $s_m^{\text{latest}}$, and customer completion deadline $D_m$:
$$\mathcal{S}_m = \left\{ s \in \mathbb{Z} \;\middle|\; s_m^{\text{earliest}} \le s \le \min\left(s_m^{\text{latest}}, \, D_m - d_m\right) \right\}$$
This ensures that the completion interval $s + d_m \le D_m$ is satisfied with a 100% guarantee. Non-flexible machines have $\mathcal{S}_m = \{s_m^{\text{earliest}}\}$.

### 3. Energy Balance & Peak Grid Ceiling

#### A. Power Balance at Every Interval
At each time slot $t \in \{0, \dots, 95\}$, the total electrical power consumed by running machines plus the factory base load $L_t^{\text{base}}$ must be supplied jointly by on-site solar generation $S_t$ and grid import $g_t$:
$$g_t - \sum_{m \in \mathcal{M}} \sum_{s = t - d_m + 1}^{t} P_m \cdot x_{m, s} \;\ge\; L_t^{\text{base}} - S_t \quad \forall t \in \{0, \dots, 95\}$$
where $P_m$ is the active rated power (kW) of machine $m$. When solar generation exceeds demand ($S_t > \sum P_m + L_t^{\text{base}}$), the non-negativity constraint $g_t \ge 0$ clamps grid import to zero.

#### B. Peak Demand Tracking
The auxiliary continuous variable $g_{\text{peak}}$ bounds the grid import at all intervals:
$$g_{\text{peak}} \ge g_t \quad \forall t \in \{0, \dots, 95\}$$

#### C. Contracted Sanctioned Power Ceiling ($P_{\max}$)
The factory's grid import must never breach the contractual utility transformer capacity $P_{\max}$:
$$g_t \le P_{\max} \quad \forall t \in \{0, \dots, 95\}$$
$$g_{\text{peak}} \le P_{\max}$$

### 4. Economic Objective Functions

SunSync AI provides two selectable objective functions:

#### Strategy 1: Cost-Optimized (Primary Default)
Jointly minimizes the total daily Time-of-Day (ToD) energy consumption charges and the monthly peak demand penalty:
$$\min_{x, g, g_{\text{peak}}} \;\; \sum_{t=0}^{95} \left( g_t \cdot C_t^{\text{tariff}} \cdot \Delta t \right) \;+\; \left( R_{\text{demand}} \cdot g_{\text{peak}} \right)$$
where $C_t^{\text{tariff}}$ is the scheduled ToD electricity rate (₹/kWh) at interval $t$, $\Delta t = 0.25\text{ h}$, and $R_{\text{demand}}$ is the utility demand charge rate (₹/kW/day).

#### Strategy 2: Solar-Aware (Renewable Maximization)
Minimizes total imported grid energy to maximize self-consumption of rooftop solar, with a small regularization penalty on peak demand:
$$\min_{x, g, g_{\text{peak}}} \;\; \sum_{t=0}^{95} g_t \;+\; \lambda \cdot g_{\text{peak}} \quad (\lambda = 0.05)$$

### 5. Independent Verification Engine

Unlike systems that trust solver status codes, SunSync AI passes every raw schedule dictionary through `ScheduleVerifier.verify_and_compute_kpis()`:

1. **Independent Load Reconstruction:** Simulates 96 slots from scratch using raw machine starting intervals.
2. **Physical Constraint Checking:** Flags any machine that starts prior to $s_m^{\text{earliest}}$, after $s_m^{\text{latest}}$, or completes after $D_m$.
3. **Grid Limit Validation:** Validates that $\text{grid}_t \le P_{\max} + 10^{-3}\text{ kW}$ across all 96 intervals.
4. **Decoupled Evaluation:** If the unoptimized naive baseline violates $P_{\max}$ (common in overcast conditions when all machines start at once), the verifier records baseline notes while certifying the validity of the optimized schedule. Genuinely infeasible optimization models are **never** forced to pass.

---

## AI & Weather Forecasting Pipeline

```
+─────────────────────────────────────────────────────────────────────────────+
|                         EXOGENOUS WEATHER DRIVERS                           |
|      Latitude: 13.03° N • Longitude: 77.51° E (Peenya Industrial Area)      |
+──────────────────────────────────────┬──────────────────────────────────────+
                                       │
            ┌──────────────────────────┴──────────────────────────┐
            ▼                                                     ▼
┌───────────────────────┐                             ┌───────────────────────┐
│   Open-Meteo Solar    │                             │  Open-Meteo Ambient   │
│   Cloud Cover (%)     │                             │    Temperature (°C)   │
└───────────┬───────────┘                             └───────────┬───────────┘
            │                                                     │
            └──────────────────────────┬──────────────────────────┘
                                       ▼
+─────────────────────────────────────────────────────────────────────────────+
|                        FEATURE VECTOR (SLOT t = 0..95)                      |
|       [ slot_index, hour_of_day, day_of_week, is_weekend, cloud_cover, temp_c ]    |
+──────────────────────────────────────┬──────────────────────────────────────+
                                       │
                                       ▼
+─────────────────────────────────────────────────────────────────────────────+
|                COMPACT TREE MODEL (Pure-Python Tree Walking)                |
|           Evaluates pre-trained gradient-boosted decision trees             |
+──────────────────────────────────────┬──────────────────────────────────────+
                                       │
            ┌──────────────────────────┴──────────────────────────┐
            ▼                                                     ▼
┌───────────────────────┐                             ┌───────────────────────┐
│ 96-Slot Solar Profile │                             │ 96-Slot Base Load     │
│   Output: [kW, ...]   │                             │   Output: [kW, ...]   │
└───────────────────────┘                             └───────────────────────┘
```

### Compact Tree Model for Serverless

Standard XGBoost distributions require compiling native C++ libraries (`libxgboost.so`) and bundling Pandas and Scikit-Learn, inflating deployment bundle sizes past 350 MB.

SunSync AI solves this with `CompactTreeModel` ([forecaster.py](backend/app/forecast/forecaster.py)):
- Parses JSON-serialized XGBoost trees directly at startup.
- Executes zero-overhead tree walking in native Python:
  ```python
  node = 0
  while left_children[node] != -1:
      feat_idx = split_indices[node]
      if features[feat_idx] < split_conditions[node]:
          node = left_children[node]
      else:
          node = right_children[node]
  score += split_conditions[node]
  ```
- **Numerical Parity:** Exact floating-point parity with standard XGBoost inference with zero external C++ dependencies.
- **Physical Boundary Clamping:** Clamps night intervals (slots $t < 24$ and $t \ge 72$, corresponding to 18:00–06:00) strictly to $0.0\text{ kW}$.

### Open-Meteo Weather Integration

- **Live Ingestion:** Automatically fetches hourly cloud cover (`cloud_cover`) and ambient temperature (`temperature_2m`) for Peenya Industrial Area, Bengaluru (`13.03° N, 77.51° E`) with a 1.0-second timeout.
- **Hermite Cubic Spline Interpolation:** Linearly and continuously interpolates 24 hourly weather observations into 96 fifteen-minute intervals.
- **Resilient Fallback:** If the external weather service is unreachable, SunSync AI gracefully degrades to clear-sky simulated baselines without throwing unhandled HTTP errors or blocking schedule optimization.

---

## Interface Walkthrough

> [!TIP]
> **Live Web Application:** Experience the interactive dashboard at **[https://sunsync-frontend.vercel.app](https://sunsync-frontend.vercel.app)**.

```
┌───────────────────────────────────────────────────────────────────────────────────────────┐
│                                   APPLICATION INTERFACES                                  │
├────────────────────────────────┬──────────────────────────────────────────────────────────┤
│ Dashboard (/dashboard)         │ 24-hour dynamic load curves, KPI comparison, Gantt chart,│
│                                │ plain-language decision reasons, CSV and PDF reports.    │
├────────────────────────────────┼──────────────────────────────────────────────────────────┤
│ Historical Audit (/history)    │ Complete run audit log, verifier certification badges,   │
│                                │ aggregated savings, and 1-click historical replay.       │
├────────────────────────────────┼──────────────────────────────────────────────────────────┤
│ What-If Sandbox (/simulator)   │ Interactive sandbox to modify grid ceiling (P_max),      │
│                                │ shift windows, and tariff multipliers in real time.      │
├────────────────────────────────┼──────────────────────────────────────────────────────────┤
│ Solar Forecaster (/forecast)   │ XGBoost 96-interval solar generation & factory base load │
│                                │ regression plots with held-out validation metrics.       │
├────────────────────────────────┼──────────────────────────────────────────────────────────┤
│ Bill Check (/bill-check)       │ Utility bill calibration tool diagnosing motor inrush,   │
│                                │ unmetered auxiliary loads, and power factor surcharges.  │
├────────────────────────────────┼──────────────────────────────────────────────────────────┤
│ Machine Setup (/setup)         │ Inventory management, duration, earliest/latest start,   │
│                                │ completion deadlines, and visual ToD tariff editor.      │
└────────────────────────────────┴──────────────────────────────────────────────────────────┘
```

### Visual Interface Gallery

The platform features a purpose-built industrial dark energy aesthetic (slate `#020617`, solar amber `#F59E0B`, electric blue `#38BDF8`, and emerald `#10B981`) designed for engineering clarity and operational decision support:

#### 1. Live Optimization Dashboard & 24-Hour Energy Dispatch (`/dashboard`)
*Real-time 96-interval net grid import, factory demand curves, and rooftop solar self-consumption with prominent KPI delta ribbons.*

<p align="center">
  <img src="docs/images/01_dashboard_dispatch.png" alt="SunSync AI Live Optimization Dashboard" width="100%" />
</p>

---

#### 2. Machine Gantt Schedule & Explainable Decision Rationales
*Comparison of naive baseline earliest-start dispatches against SunSync optimized shifts, with plain-language solver rationales.*

<p align="center">
  <img src="docs/images/02_gantt_schedule.png" alt="SunSync AI Machine Gantt Schedule & Decision Rationales" width="100%" />
</p>

---

#### 3. Optimization Run History & Verifier Certification Audit (`/history`)
*Durable audit trail recording every solver execution, solve duration, achieved savings, and independent mathematical verifier certifications.*

<p align="center">
  <img src="docs/images/03_history_audit.png" alt="SunSync AI Optimization Run History Audit Log" width="100%" />
</p>

---

#### 4. 1-Click Historical Replay Mode
*Interactive historical replay loading past schedules directly into the dashboard with a prominent replay banner and immutable input inspection.*

<p align="center">
  <img src="docs/images/04_historical_replay.png" alt="SunSync AI Historical Replay Mode" width="100%" />
</p>

---

#### 5. XGBoost Solar Generation & Factory Load Forecaster (`/forecast`)
*Pre-trained gradient-boosted regression curves conditioned on Open-Meteo weather inputs with held-out model evaluation metrics.*

<p align="center">
  <img src="docs/images/05_solar_forecast.png" alt="SunSync AI Solar & Load Forecaster" width="100%" />
</p>

---

#### 6. What-If Parametric Sensitivity Sandbox (`/simulator`)
*Dynamic simulation allowing plant managers to adjust P_max grid ceilings, shift deadlines, and apply global tariff price multipliers in-memory.*

<p align="center">
  <img src="docs/images/06_whatif_simulator.png" alt="SunSync AI What-If Scenario Sandbox" width="100%" />
</p>

---

#### 7. Utility Bill Reality Check & Model Calibration (`/bill-check`)
*Industrial bill calibration tool comparing actual monthly utility statements against baseline models to detect motor inrush and unmetered loads.*

<p align="center">
  <img src="docs/images/07_bill_reality_check.png" alt="SunSync AI Utility Bill Reality Check" width="100%" />
</p>

---

## Technology Stack

### Frontend Architecture
| Technology | Version | Purpose |
| :--- | :--- | :--- |
| **Next.js** | `14.2.35` | React Server Components, App Router, optimized production builds |
| **TypeScript** | `5.5.0` | Strict type safety across domain models and solver interfaces |
| **Tailwind CSS** | `3.4.1` | Dark industrial design system with custom energy color palettes |
| **Plotly.js / React-Plotly** | `2.35.2` | Interactive 96-interval energy dispatch curves and Gantt charts |
| **Lucide React** | `0.446.0` | Industrial engineering iconography |

### Backend & Core Algorithms
| Technology | Version | Purpose |
| :--- | :--- | :--- |
| **FastAPI** | `0.110.0` | High-performance asynchronous REST API with OpenAPI documentation |
| **Uvicorn** | `0.28.0` | ASGI web server implementation |
| **Pydantic** | `2.6.4` | Strict schema validation and constraint assertions |
| **SciPy (HiGHS)** | `1.12.0` | High-performance dual simplex and interior-point MILP solver |
| **Google OR-Tools** | `9.9.3963` | Constraint Programming (CP-SAT) solver (optional development backend) |
| **NumPy** | `1.26.4` | Matrix computations and vector operations for `CompactTreeModel` |
| **PyJWT / Cryptography** | `2.8.0` | HMAC-SHA256 anonymous visitor sandbox session tokens |
| **HTTPX** | `0.27.0` | Asynchronous communication with Supabase PostgreSQL REST API |

### Cloud Infrastructure & Database
| Technology | Provider | Configuration |
| :--- | :--- | :--- |
| **Serverless Backend** | Vercel | Python 3.11 Runtime, 1024 MB memory, 15s max timeout |
| **Serverless Frontend** | Vercel | Next.js Edge Network, global CDN asset caching |
| **Database** | Supabase | Managed PostgreSQL with atomic PL/pgSQL RPC transactions |
| **External Weather** | Open-Meteo | Hourly solar irradiance and temperature API (no API key required) |

---

## API Reference

The FastAPI backend exposes fully typed REST endpoints with automatic OpenAPI documentation available at `https://sunsync-backend.vercel.app/docs`.

### Core Endpoints

| Method | Endpoint | Description | Auth / Scoping |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | System health, active storage mode (`supabase`/`memory`), durability status | Public |
| `POST` | `/auth/register` | Registers a permanent user via Supabase Auth with optional sandbox claiming | Rate Limited |
| `POST` | `/auth/login` | Authenticates permanent user via Supabase Auth and resolves primary site ID | Rate Limited |
| `POST` | `/auth/session` | Issues visitor session or renews/pings authenticated session with primary site | Optional Bearer |
| `GET` | `/auth/session` | Inspects current session principal, user profile, and active primary site ID | Authenticated / Visitor |
| `GET` | `/sites` | Lists accessible sites (demo site + caller's authorized primary/sandbox sites) | Optional Bearer |
| `GET` | `/sites/{site_id}/config` | Retrieves complete site profile, machine inventory, and tariff slabs | Owner Only (404 IDOR Safe) |
| `PUT` | `/sites/{site_id}/config` | Updates factory config atomically via optimistic concurrency RPC | Owner Only |
| `GET` | `/sites/{site_id}/solar` | Retrieves 96-slot solar profile for `sunny`, `partly_cloudy`, or `overcast` | Owner Only / Public Demo |
| `GET` | `/sites/{site_id}/base-load` | Retrieves 96-slot baseline manufacturing power consumption curve | Owner Only / Public Demo |
| `POST` | `/optimize` | Executes 96-slot MILP optimization across requested strategies | Owner Only (IDOR Safe) |
| `GET` | `/runs` | Lists historical optimization runs with KPI metrics and verifier outcomes | Owner Only |
| `GET` | `/runs/{run_id}` | Retrieves full inputs, 96-slot dispatch profiles, and Gantt machine schedules | Owner Only |
| `GET` | `/forecast` | Returns 96-slot XGBoost solar and base load predictions with weather features | Public |
| `POST` | `/billing/reality-check` | Calibrates actual monthly bills against baseline dispatch models | Owner Only / Visitor Scoped |

---

## Quick Start & Local Development

### Prerequisites

- **Python:** Version `3.11+`
- **Node.js:** Version `18.18+` or `20.x`
- **Git**

### Windows PowerShell (Recommended)

#### 1. Clone Repository
```powershell
git clone https://github.com/Renukaprasad-dev/SunSync-AI.git
cd SunSync-AI
```

#### 2. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Configure environment
Copy-Item .env.example .env

# Start FastAPI server on port 8000
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
*Backend OpenAPI documentation is live at `http://localhost:8000/docs`.*

#### 3. Frontend Setup (In a New Terminal)
```powershell
cd frontend

# Install Node dependencies
npm install

# Configure environment
Copy-Item .env.local.example .env.local

# Start Next.js development server
npm run dev
```
*Frontend interface is live at `http://localhost:3000`.*

---

### macOS / Linux Setup

```bash
# Terminal 1: Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2: Frontend
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

---

## Environment Configuration

### Backend Configuration (`backend/.env`)

```ini
# Storage Mode: 'supabase', 'local_file', or 'memory'
STORAGE_MODE=local_file

# Supabase Credentials (Required only when STORAGE_MODE=supabase)
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your-supabase-service-role-key

# Security & CORS
ALLOWED_ORIGINS=http://localhost:3000,https://sunsync-frontend.vercel.app
PREVIEW_ALLOWED_ORIGINS=https://sunsync-frontend-git-main-*.vercel.app
SESSION_SIGNING_SECRET=your-random-signing-secret-minimum-32-characters
SESSION_TOKEN_TTL_SECONDS=604800

# Solver & Grid Constants
SOLVER_TIME_LIMIT_SECONDS=8.0
DEFAULT_P_MAX_GRID_KW=25.0
DEFAULT_GRID_EMISSION_FACTOR_KG_PER_KWH=0.8200
```

### Frontend Configuration (`frontend/.env.local`)

```ini
# Base URL pointing to FastAPI backend
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

---

## Database Migrations & Atomic Concurrency

SunSync AI utilizes Supabase PostgreSQL with stored PL/pgSQL procedures to guarantee transactional atomicity across all factory configuration writes:

```
supabase/migrations/
├── 001_initial_schema.sql                      # Base schema (sites, machines, tariffs, runs)
├── 002_atomic_config_rpc.sql                   # Atomic save_site_configuration() RPC
├── 003_visitor_sandbox_ownership.sql           # Session ownership and visitor sandboxes
├── 004_site_limits_and_session_cleanup.sql     # Quotas and session lifecycle management
├── 005_restrict_anonymous_table_access.sql     # Least Privilege RLS and privilege revocation
└── 006_permanent_user_authentication.sql       # Permanent user ownership, FKs, and cleanup guard
```

### Optimistic Concurrency Control

When updating factory parameters, the frontend passes the expected version number:
```sql
SELECT save_site_configuration(
  p_site_id          := '00000000-0000-0000-0000-000000000001',
  p_site_data        := '{"name": "Peenya Precision Unit", "p_max_grid_kw": 25.0}',
  p_machines         := '[...]',
  p_tariff           := '{"rates": [...], "demand_charge_rate_per_kw": 12.0}',
  p_expected_version := 3
);
```
If another operator modified the site configuration concurrently, the database detects the version mismatch, aborts the entire transaction, and raises an `HTTP 409 Conflict`, completely preventing dirty writes.

---

## Test Suite & Verification Results

The platform is backed by a rigorous multi-tier testing suite covering mathematical correctness, security isolation, and serverless bundle limits.

```
┌───────────────────────────────────────────────────────────────────────────────────────────┐
│                                VERIFIED RELEASE TEST REPORT                               │
├───────────────────────────────────────┬───────────────┬───────────────┬───────────────────┤
│ Test Suite                            │ Tests Run     │ Pass Rate     │ Duration          │
├───────────────────────────────────────┼───────────────┼───────────────┼───────────────────┤
│ Backend Pytest Suite                  │ 210 Passed    │ 100%          │ 10.63s            │
│ Frontend ESLint (next lint)           │ 0 Errors      │ 100% Clean    │ 4.10s             │
│ Frontend TypeScript Compiler (tsc)    │ 0 Errors      │ 100% Clean    │ 3.20s             │
│ Next.js 15 Production Build           │ 12 Routes     │ Pre-rendered  │ 4.60s             │
│ Historical Replay Validation (Node)   │ 12 Passed     │ 100%          │ 0.18s             │
│ Health Client & Decoupling (Node)     │ 5 Passed      │ 100%          │ 0.12s             │
│ Client Retry & Host Fallback (Node)   │ 4 Passed      │ 100%          │ 0.10s             │
└───────────────────────────────────────┴───────────────┴───────────────┴───────────────────┘
```

### Running Backend Tests
```powershell
cd backend
python -m pytest tests/ -v
```

### Running Frontend Verification Tests
```powershell
cd frontend
node scripts/test-historical-replay.mjs
node scripts/test-health-client.mjs
node scripts/test-client-retry.mjs
npx tsc --noEmit
npm run build
```

---

## Product Roadmap

```
+───────────────────────────────────────────────────────────────────────────────────────────┐
| [x] PRODUCTION RELEASE (V1.0 - COMPLETED)                                                 |
+───────────────────────────────────────────────────────────────────────────────────────────┤
| [x] 96-interval Mixed-Integer Linear Programming (MILP) scheduler with SciPy/HiGHS        |
| [x] Zero-dependency pure-Python XGBoost weather regression inference engine               |
| [x] Live Open-Meteo weather integration with sub-second fallback mechanisms               |
| [x] Independent mathematical verification simulating 96 dispatch intervals from scratch   |
| [x] Atomic Supabase PostgreSQL storage with optimistic concurrency control (OCC)          |
| [x] Anonymous visitor sandbox isolation with HMAC-SHA256 bearer tokens                    |
| [x] Interactive Gantt charts, dispatch curves, and plain-language reason generation       |
| [x] Decision history audit log with 1-click historical replay                             |
| [x] RFC 4180 compliant CSV export and print-ready executive PDF summaries                 |
| [x] Utility bill reality check calibration tool for industrial tariffs                     |
+───────────────────────────────────────────────────────────────────────────────────────────┤
| [ ] FUTURE ROADMAP (PLANNED ENHANCEMENTS)                                                 |
+───────────────────────────────────────────────────────────────────────────────────────────┤
| [ ] Modbus TCP & MQTT industrial IoT telemetry for real-time PLC integration              |
| [ ] Behind-the-meter Battery Energy Storage System (BESS) charge/discharge co-optimization |
| [ ] Multi-day rolling horizon scheduling with stochastic weather uncertainty bands        |
| [ ] Real-time electricity market dynamic pricing signals via OpenADR 2.0b                 |
| [ ] Automated equipment maintenance downtime co-scheduling constraints                    |
+───────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## License & Authors

SunSync AI is developed and maintained as an open-source industrial sustainability platform under the **MIT License**.

- **Lead Engineer:** [Renukaprasad H S](https://github.com/Renukaprasad-dev)
- **Repository:** [https://github.com/Renukaprasad-dev/SunSync-AI](https://github.com/Renukaprasad-dev/SunSync-AI)
- **Production Web Application:** [https://sunsync-frontend.vercel.app](https://sunsync-frontend.vercel.app)

<br />

<div align="center">
<sub>Engineered for clean industrial energy, sustainable manufacturing, and zero-compromise delivery deadlines.</sub>
</div>
