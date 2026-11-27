# SunSync AI — Production Changelog

All notable changes to the SunSync AI platform are documented in this file in adherence with Keep a Changelog standards.

---

## [2.1.0-RECOVERY] — November 2026

### Added
- **Resilient Degraded Memory Fallback:** `DataRepository` in `backend/app/core/db.py` now automatically catches remote database network errors (`httpx.ConnectError`, `httpx.TimeoutException`, DNS failure) and seamlessly provisions an ephemeral in-memory visitor sandbox rather than throwing HTTP 503.
- **Tri-Stage Health Diagnostic Suite:**
  - `GET /health`: Actively verifies database connectivity and returns real round-trip latency, connection state, and degraded mode flags.
  - `GET /health/ready`: Readiness probe verifying mathematical solvers (`scipy_highs`, `ortools_cpsat`) and forecaster models are initialized.
  - `GET /health/database`: Detailed database diagnostic reporting exact connection status and driver errors.
- **Degraded Mode Visual Indication:** Added amber `API: degraded (fallback)` status badge and top notification banner in `frontend/src/components/navbar.tsx`.
- **Executive Energy Directives Engine:** `ReasonEngine.generate_recommendations()` in `backend/app/scheduler/reason_engine.py` automatically produces plain-language directives for peak demand reduction, solar self-consumption gains, monthly cost savings, and carbon abatement.
- **Executive Directives UI:** `ReasonPanel` in `frontend/src/components/reason-card.tsx` presents operational recommendations in a prominent ribbon.
- **Automated Regression Tests:** Added `backend/tests/test_health_and_degraded.py` and `test_recommendation_engine_generation` in `backend/tests/test_scheduler.py`.
- **Comprehensive Documentation Suite:** Authored 11 in-depth engineering documents covering audit, architecture, database schemas, APIs, MILP mathematical formulation, forecasting models, testing reports, deployment guides, production readiness, and roadmap.

### Fixed
- **Single-Point-of-Failure Database Lockout:** Eliminated hard application crashes (`"Database service is currently unreachable"`) when third-party Supabase compute instances are paused or DNS is unavailable.
- **Stateless Operation Decoupling:** Decoupled What-If simulations, utility bill reality checks, solar forecasts, and live demo runs from mandatory database token acquisition.
- **Frontend Link Element Import:** Corrected invalid `import Link from "react"` to `import Link from "next/link"` in `frontend/src/app/page.tsx`.
- **Historical Run Optimization Status:** Prevented genuinely infeasible runs from being misclassified as successful during summary reconstruction.
- **CSV Data Sanitization:** Comprehensive CSV escaping for commas, quotes, and newlines in dashboard dispatch export.

### Changed
- Total automated backend tests expanded from 168 to 171 passing cases.
- Next.js production bundle optimized across all 10 application routes.

---

## [2.0.0] — November 2026
- Redesigned root documentation and hero visual architecture.
- Added live demo screenshot gallery in `docs/images/`.
- Introduced dual-solver architecture supporting SciPy HiGHS and Google OR-Tools CP-SAT.
- Implemented `CompactTreeModel` zero-dependency XGBoost inference engine.

---

## [1.0.0] — Initial Release
- Core MILP solar-aware scheduling algorithm.
- Initial dashboard, machine setup, and historical run logging.
