# SunSync AI — PostgreSQL Database Schema & Migration Specification

**Database Engine:** PostgreSQL 15 (Supabase Cloud)  
**ORM / Data Access:** Direct HTTPS REST API (`/rest/v1`) & Stored Database Functions (`/rest/v1/rpc`)  
**Security Model:** Row-Level Security (RLS) with Anonymous Session Ownership  

---

## 1. Entity-Relationship Model

```mermaid
erDiagram
    SITES ||--o{ MACHINES : contains
    SITES ||--o{ TARIFFS : defines
    SITES ||--o{ SOLAR_PROFILES : records
    SITES ||--o{ BASE_LOADS : configures
    SITES ||--o{ OPTIMIZATION_RUNS : logs

    SITES {
        uuid id PK
        text name
        text location
        numeric p_max_grid_kw
        numeric solar_capacity_kw
        text currency
        numeric grid_emission_factor_kg_per_kwh
        text owner_session_id
        integer version
        timestamptz created_at
        timestamptz updated_at
    }

    MACHINES {
        uuid id PK
        uuid site_id FK
        text name
        numeric power_kw
        integer duration_intervals
        integer earliest_start
        integer latest_start
        integer deadline_interval
        boolean flexible
        timestamptz created_at
    }

    TARIFFS {
        uuid id PK
        uuid site_id FK
        text name
        numeric demand_charge_rate_per_kw
        text currency
        jsonb rates_json
        timestamptz created_at
    }

    SOLAR_PROFILES {
        uuid id PK
        uuid site_id FK
        text scenario
        numeric peak_kw
        jsonb generation_json
        timestamptz created_at
    }

    BASE_LOADS {
        uuid id PK
        uuid site_id FK
        jsonb load_json
        timestamptz created_at
    }

    OPTIMIZATION_RUNS {
        uuid id PK
        uuid site_id FK
        text scenario
        text solver_name
        jsonb inputs
        jsonb results
        text status
        integer solver_duration_ms
        boolean verifier_passed
        timestamptz created_at
    }
```

---

## 2. Table Definitions & Constraints

### 2.1 `sites`
Primary entity representing a physical or sandboxed manufacturing facility.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `uuid` | `PRIMARY KEY, DEFAULT gen_random_uuid()` | Unique site identifier. |
| `name` | `text` | `NOT NULL` | Factory name (e.g., Peenya Precision). |
| `location` | `text` | `NOT NULL` | Geographic location for solar irradiance. |
| `p_max_grid_kw` | `numeric(8,2)` | `NOT NULL, CHECK (p_max_grid_kw > 0)` | Contract demand limit in kW. |
| `solar_capacity_kw` | `numeric(8,2)` | `DEFAULT 0.0, CHECK (solar_capacity_kw >= 0)` | Rooftop solar peak capacity. |
| `currency` | `text` | `DEFAULT 'INR'` | Financial denomination. |
| `grid_emission_factor_kg_per_kwh` | `numeric(6,4)` | `DEFAULT 0.8200` | Grid carbon intensity ($0.82\text{ kg CO}_2/\text{kWh}$). |
| `owner_session_id` | `text` | `INDEXED` | Scoped anonymous visitor JWT subject. |
| `version` | `integer` | `DEFAULT 1, NOT NULL` | Optimistic locking counter. |
| `created_at` | `timestamptz` | `DEFAULT NOW()` | Record creation timestamp. |
| `updated_at` | `timestamptz` | `DEFAULT NOW()` | TTL cleanup activity timestamp. |

### 2.2 `machines`
Manufacturing machinery connected to factory electrical bus.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `uuid` | `PRIMARY KEY` | Machine unique identifier. |
| `site_id` | `uuid` | `REFERENCES sites(id) ON DELETE CASCADE` | Associated factory site. |
| `name` | `text` | `NOT NULL` | Asset label (e.g., CNC Milling Center). |
| `power_kw` | `numeric(8,2)` | `NOT NULL, CHECK (power_kw > 0)` | Active electrical rating in kW. |
| `duration_intervals` | `integer` | `NOT NULL, CHECK (duration_intervals > 0 AND duration_intervals <= 96)` | Required processing duration in 15-min intervals. |
| `earliest_start` | `integer` | `NOT NULL, CHECK (earliest_start >= 0 AND earliest_start < 96)` | Earliest allowable start interval. |
| `latest_start` | `integer` | `NOT NULL, CHECK (latest_start >= earliest_start AND latest_start < 96)` | Latest allowable start interval. |
| `deadline_interval` | `integer` | `NOT NULL, CHECK (deadline_interval <= 96)` | Strict deadline bound. |
| `flexible` | `boolean` | `NOT NULL DEFAULT TRUE` | Shiftable flag (True = MILP, False = Fixed). |

---

## 3. Atomic Stored Functions & Concurrency Control

### 3.1 `create_owned_site_with_limit` (Advisory Lock RPC)
Prevents malicious quota exhaustion by serializing creation under a Postgres session advisory lock:
```sql
CREATE OR REPLACE FUNCTION create_owned_site_with_limit(
    p_site_data jsonb,
    p_owner_session_id text,
    p_max_sites integer
) RETURNS jsonb AS $$
DECLARE
    v_lock_key bigint;
    v_count integer;
    v_site jsonb;
BEGIN
    v_lock_key := ('x' || substr(md5(p_owner_session_id), 1, 16))::bit(64)::bigint;
    PERFORM pg_advisory_xact_lock(v_lock_key);

    SELECT count(*) INTO v_count FROM sites WHERE owner_session_id = p_owner_session_id;
    IF v_count >= p_max_sites THEN
        RETURN jsonb_build_object('limit_reached', true);
    END IF;

    INSERT INTO sites (id, name, location, p_max_grid_kw, solar_capacity_kw, currency, grid_emission_factor_kg_per_kwh, owner_session_id, version, created_at, updated_at)
    VALUES (
        (p_site_data->>'id')::uuid,
        p_site_data->>'name',
        p_site_data->>'location',
        (p_site_data->>'p_max_grid_kw')::numeric,
        (p_site_data->>'solar_capacity_kw')::numeric,
        p_site_data->>'currency',
        (p_site_data->>'grid_emission_factor_kg_per_kwh')::numeric,
        p_owner_session_id,
        1, NOW(), NOW()
    ) RETURNING to_jsonb(sites.*) INTO v_site;

    RETURN jsonb_build_object('limit_reached', false, 'site', v_site);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
```

---

## 4. Migration Progression (001 to 005)

- **`001_initial_schema.sql`**: Baseline tables, relations, and initial Peenya demo dataset.
- **`002_rls_policies.sql`**: Public read access on demo site; owner-scoped read/write on sandboxed sites.
- **`003_atomic_save_config.sql`**: Atomic multi-entity configuration update with optimistic lock check.
- **`004_site_limits_and_session_cleanup.sql`**: Advisory lock RPC and automated 48-hour sandbox pruning.
- **`005_fix_rls_and_privileges.sql`**: Strict grants ensuring service-role table privileges and sequence access.
