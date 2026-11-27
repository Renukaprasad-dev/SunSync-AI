# SunSync AI — System Architecture & Engineering Blueprint

**Document Version:** 2.0.0  
**Target Environments:** Vercel Serverless (Next.js 14 & Python FastAPI), Supabase Cloud  
**System Category:** Solar-Aware Industrial Energy Decision Support System (DSS)  

---

## 1. System Context (C4 Level 1)

SunSync AI bridges small-to-medium industrial enterprises (MSMEs) with renewable rooftop generation and utility grid tariffs.

```mermaid
graph TD
    User["Factory Operations Manager"] -->|Configures machines & reviews dispatches| WebApp["SunSync AI Web Application (Next.js 14)"]
    WebApp -->|REST API & JWT bearer sessions| BackendAPI["SunSync AI Backend API (FastAPI)"]
    BackendAPI -->|Mathematical optimization| Solvers["Dual MILP Engine (SciPy HiGHS & Google OR-Tools)"]
    BackendAPI -->|Solar/load prediction| Forecaster["CompactTreeModel (Zero-Dependency XGBoost)"]
    BackendAPI -->|Live weather sync| OpenMeteo["Open-Meteo Weather API"]
    BackendAPI -->|Durable multi-user storage| SupabaseDB["Supabase PostgreSQL 15 (REST / RPC)"]
    BackendAPI -->|Graceful fallback| InMemoryStore["In-Memory Sandboxed Store"]
```

---

## 2. Container Architecture (C4 Level 2)

```mermaid
graph TB
    subgraph Frontend["Frontend Container (Vercel Edge / CDN)"]
        UI["React 18 SPA (Next.js App Router)"]
        Navbar["Navbar & Real-Time Health Badge"]
        Gantt["Gantt Schedule Visualizer"]
        PlotlyCharts["Dynamic Plotly Solar Dispatch"]
        ClientAPI["Typed Fetch Client (fetchWithFallback)"]
    end

    subgraph Backend["Backend Container (Vercel Python 3.11 Serverless)"]
        FastAPIApp["FastAPI REST Application"]
        AuthMiddleware["Anonymous JWT Session Limiter"]
        HealthModule["Tri-Stage Health Prober (/health, /ready, /database)"]
        OptRouter["Optimization & Scenarios Router"]
        SchedulerService["Scheduler & Reason Engine Service"]
        DualSolvers["HiGHS MILP / OR-Tools CP-SAT"]
        Verifier["Independent Schedule Verifier"]
        ForecasterEngine["96-Interval XGBoost Predictor"]
        DataRepo["DataRepository (Resilient Storage Router)"]
    end

    subgraph Persistence["Storage Tier"]
        Postgres["Supabase PostgreSQL (Advisory Locks, RLS, RPCs)"]
        LocalCache["In-Memory Ephemeral Sandbox"]
    end

    UI --> ClientAPI
    ClientAPI -->|HTTPS / JSON| FastAPIApp
    FastAPIApp --> AuthMiddleware
    FastAPIApp --> HealthModule
    FastAPIApp --> OptRouter
    OptRouter --> SchedulerService
    SchedulerService --> DualSolvers
    DualSolvers --> Verifier
    OptRouter --> ForecasterEngine
    FastAPIApp --> DataRepo
    DataRepo -->|REST v1 / Advisory Lock| Postgres
    DataRepo -.->|Fallback on ConnectError| LocalCache
```

---

## 3. Storage Mode & Degraded Fallback State Machine

To prevent third-party database downtime from crippling mathematical optimization, SunSync AI implements an automatic degraded state machine:

```mermaid
stateDiagram-v2
    [*] --> Probing: Application Startup
    Probing --> Connected: Supabase Responds (HTTP 200, < 1.5s)
    Probing --> Degraded: Supabase DNS/Timeout/ConnectError

    state Connected {
        [*] --> PersistentWrite
        PersistentWrite --> AuditRuns: Writes to Postgres via RPC
    }

    state Degraded {
        [*] --> EphemeralSandbox
        EphemeralSandbox --> MemoryDispatch: Operates in memory
        MemoryDispatch --> WarningBanner: X-Database-Degraded Header
    }

    Connected --> Degraded: Network Error / Project Paused
    Degraded --> Connected: Background Ping Succeeds (10s TTL)
```

---

## 4. Mathematical Solver Architecture

The scheduling core utilizes a dual-engine architecture:
1. **Primary Solver:** **SciPy HiGHS (`scipy.optimize.milp`)** — Ultra-lightweight, zero C++ binding overhead, highly efficient for continuous-relaxed branch-and-cut linear optimization.
2. **Deterministic Solver:** **Google OR-Tools CP-SAT (`ortools.sat.python.cp_model`)** — Integer-domain constraint programming solver used for strict multi-resource scheduling and boundary benchmarking.
3. **Independent Verifier (`ScheduleVerifier`):** Pure Python verification harness executing outside the solver routines. Recalculates total energy consumption, grid import, demand peaks, electricity costs, and constraint compliance without referencing solver objective weights.

---

## 5. Zero-Dependency ML Inference Architecture

To remain within Vercel's strict 250 MB serverless deployment quota, standard `xgboost` (138 MB) and `pandas` were replaced with **`CompactTreeModel`**:
- Evaluates tree ensembles directly from JSON tree structures.
- Computes node splits, condition comparisons, and leaf sum evaluations in pure Python with exact floating-point parity ($\Delta < 10^{-7}$).
- Reduces backend container size from 280 MB to 38 MB.
