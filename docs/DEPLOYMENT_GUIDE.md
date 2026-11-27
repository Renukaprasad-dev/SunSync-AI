# SunSync AI — Production Deployment & Operations Guide

**Platform:** Vercel Serverless (Frontend & Backend)  
**Database:** Supabase Cloud (PostgreSQL 15)  
**Domain Strategy:** Decoupled Micro-Frontend & API Service  

---

## 1. Production Architecture & Project Topology

SunSync AI is separated into two dedicated Vercel production projects within the same GitHub repository (`https://github.com/Renukaprasad-dev/SunSync-AI`):

| Project Name | Vercel Project ID | Root Directory | Production URL |
| :--- | :--- | :--- | :--- |
| **`sunsync-backend`** | `prj_PiIEYqXHPFlaLdbovVZYcmh3EdSy` | `backend` | `https://sunsync-backend.vercel.app` |
| **`sunsync-frontend`** | `prj_fD12n8K7P07wS8Y5u9xM1aZ3bC4d` | `frontend` | `https://sunsync-frontend.vercel.app` |

---

## 2. Environment Variables Configuration

### 2.1 Backend Environment Variables (`sunsync-backend`)

| Variable Name | Required | Example / Default Value | Purpose |
| :--- | :---: | :--- | :--- |
| `ALLOWED_ORIGINS` | **Yes** | `https://sunsync-frontend.vercel.app` | Explicit CORS allowed origins (No wildcards). |
| `SESSION_SIGNING_SECRET` | **Yes** | `[32+ Char High-Entropy Secret]` | HMAC-SHA256 signature key for visitor JWTs. |
| `STORAGE_MODE` | No | `supabase` | Storage engine (`supabase`, `local_file`, `memory`). |
| `SUPABASE_URL` | No | `https://<project-ref>.supabase.co` | Supabase REST endpoint URL. |
| `SUPABASE_SERVICE_ROLE_KEY` | No | `eyJhbGciOiJIUzI1Ni...` | Supabase service-role administrative key. |
| `SESSION_ISSUANCE_MAX_REQUESTS` | No | `30` | Rate limiter threshold for session issuance. |

### 2.2 Frontend Environment Variables (`sunsync-frontend`)

| Variable Name | Required | Value | Purpose |
| :--- | :---: | :--- | :--- |
| `NEXT_PUBLIC_API_BASE_URL` | **Yes** | `https://sunsync-backend.vercel.app` | Target backend REST API endpoint. |

---

## 3. Database Migration Deployment Procedure

When applying database schema updates to Supabase:
1. Access the Supabase SQL Editor.
2. Execute migration scripts in strict sequential order:
   - `supabase/migrations/001_initial_schema.sql`
   - `supabase/migrations/002_rls_policies.sql`
   - `supabase/migrations/003_atomic_save_config.sql`
   - `supabase/migrations/004_site_limits_and_session_cleanup.sql`
   - `supabase/migrations/005_fix_rls_and_privileges.sql`
3. Verify RPC function availability:
```sql
SELECT routine_name FROM information_schema.routines 
WHERE routine_schema = 'public' AND routine_name = 'create_owned_site_with_limit';
```

---

## 4. Zero-Downtime Deployment Sequence

```mermaid
sequenceDiagram
    autonumber
    actor DevOps as Release Engineer
    participant Git as GitHub (main)
    participant VercelB as Vercel (sunsync-backend)
    participant VercelF as Vercel (sunsync-frontend)
    participant Live as Live Production Users

    DevOps->>Git: Commit verified changes (fix/production-recovery)
    DevOps->>VercelB: Deploy Backend to Production
    VercelB-->>DevOps: Deployment Ready (sunsync-backend.vercel.app)
    DevOps->>VercelB: Probe GET /health, /health/ready, /health/database
    Note over DevOps,VercelB: Verify 200 OK & database connectivity
    DevOps->>VercelF: Deploy Frontend to Production
    VercelF-->>DevOps: Deployment Ready (sunsync-frontend.vercel.app)
    DevOps->>Live: Verify Dashboard, History, What-If Simulator
```

---

## 5. Post-Deployment Health Verification Commands

```bash
# 1. Verify backend health
curl -s https://sunsync-backend.vercel.app/health | jq .

# 2. Verify solver readiness
curl -s https://sunsync-backend.vercel.app/health/ready | jq .

# 3. Verify database diagnostics
curl -s https://sunsync-backend.vercel.app/health/database | jq .

# 4. Verify CORS preflight
curl -s -I -X OPTIONS https://sunsync-backend.vercel.app/auth/session \
  -H "Origin: https://sunsync-frontend.vercel.app" \
  -H "Access-Control-Request-Method: POST"
```
