-- Supabase Migration: 006_permanent_user_authentication.sql
-- Description: Introduce permanent user site ownership with strict foreign key constraints
--              and protect registered-user sites from anonymous sandbox cleanup.

-- 1. Precondition checks: Fail clearly if public.sites or auth.users is missing.
--    Do not silently create owner_user_id without a valid foreign key to auth.users(id).
DO $$
DECLARE
    v_rec RECORD;
    v_correct_fk_exists BOOLEAN := FALSE;
    v_data_type TEXT;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'sites'
    ) THEN
        RAISE EXCEPTION 'Table public.sites does not exist. Ensure migrations 001-005 are applied before migration 006.';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'auth' AND table_name = 'users'
    ) THEN
        RAISE EXCEPTION 'Table auth.users does not exist. Supabase Auth must be provisioned before migration 006.';
    END IF;

    -- 2. Add owner_user_id column if not already present; verify data type if present.
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'sites' AND column_name = 'owner_user_id'
    ) THEN
        ALTER TABLE public.sites
            ADD COLUMN owner_user_id UUID DEFAULT NULL;
    ELSE
        SELECT data_type INTO v_data_type
          FROM information_schema.columns
         WHERE table_schema = 'public'
           AND table_name = 'sites'
           AND column_name = 'owner_user_id';

        IF v_data_type <> 'uuid' THEN
            RAISE EXCEPTION 'Column public.sites.owner_user_id already exists with type "%" instead of UUID. Automatic type conversion is disabled. Manual review required.', v_data_type;
        END IF;
    END IF;

    -- 3. Inspect existing foreign keys on public.sites that involve owner_user_id.
    --    Validates catalog metadata: pg_constraint, pg_attribute, pg_class, pg_namespace.
    --    - If a composite foreign key involving owner_user_id is found, RAISE EXCEPTION and abort.
    --    - If single-column FK correctly references auth.users(id) with ON DELETE RESTRICT (confdeltype = 'r'),
    --      verifies it is validated (convalidated = TRUE). If NOT valid, RAISE EXCEPTION and abort.
    --    - Drops incorrect single-column foreign keys on owner_user_id (e.g. CASCADE, NO ACTION, or wrong target).
    --    - Never modifies unrelated foreign keys on other columns.
    FOR v_rec IN (
        SELECT c.conname,
               c.confdeltype,
               c.convalidated,
               f_nsp.nspname AS ref_schema,
               f_cls.relname AS ref_table,
               f_att.attname AS ref_column,
               array_length(c.conkey, 1) AS conkey_len,
               array_length(c.confkey, 1) AS confkey_len
          FROM pg_constraint c
          JOIN pg_class cls ON cls.oid = c.conrelid
          JOIN pg_namespace nsp ON nsp.oid = cls.relnamespace
          LEFT JOIN pg_class f_cls ON f_cls.oid = c.confrelid
          LEFT JOIN pg_namespace f_nsp ON f_nsp.oid = f_cls.relnamespace
          LEFT JOIN pg_attribute f_att ON f_att.attrelid = f_cls.oid AND f_att.attnum = c.confkey[1]
         WHERE nsp.nspname = 'public'
           AND cls.relname = 'sites'
           AND c.contype = 'f'
           AND EXISTS (
               SELECT 1 FROM pg_attribute a
                WHERE a.attrelid = cls.oid
                  AND a.attname = 'owner_user_id'
                  AND a.attnum = ANY(c.conkey)
           )
    ) LOOP
        -- Safety Guard: Composite foreign key must not be altered or dropped automatically
        IF v_rec.conkey_len > 1 OR v_rec.confkey_len > 1 THEN
            RAISE EXCEPTION 'Composite foreign key "%" involving owner_user_id detected on public.sites. Composite foreign keys must be reviewed and resolved manually.', v_rec.conname;
        ELSIF v_rec.ref_schema = 'auth'
           AND v_rec.ref_table = 'users'
           AND v_rec.ref_column = 'id'
           AND v_rec.confdeltype = 'r' THEN
            -- Safety Guard: Existing FK must be fully validated (convalidated = TRUE)
            IF NOT v_rec.convalidated THEN
                RAISE EXCEPTION 'Foreign key constraint "%" on public.sites(owner_user_id) references auth.users(id) with ON DELETE RESTRICT but is NOT VALID (convalidated = false). Manual validation required.', v_rec.conname;
            END IF;
            -- Verified single-column FK to auth.users(id) with ON DELETE RESTRICT already exists and is valid
            v_correct_fk_exists := TRUE;
        ELSE
            -- Replace incorrect single-column foreign key on owner_user_id
            EXECUTE format('ALTER TABLE public.sites DROP CONSTRAINT %I', v_rec.conname);
        END IF;
    END LOOP;

    -- 4. If the verified foreign key does not exist, add it with ON DELETE RESTRICT.
    IF NOT v_correct_fk_exists THEN
        ALTER TABLE public.sites
            ADD CONSTRAINT fk_sites_owner_user_id
            FOREIGN KEY (owner_user_id)
            REFERENCES auth.users(id)
            ON DELETE RESTRICT;
    END IF;
END $$;

-- 5. Index owner_user_id for rapid user-scoped queries and joins.
CREATE INDEX IF NOT EXISTS idx_sites_owner_user_id
    ON public.sites (owner_user_id);

-- 6. Update cleanup_expired_visitor_sandboxes function:
-- CRITICAL SAFETY INVARIANTS:
-- - Only purge anonymous visitor sandboxes (where owner_session_id IS NOT NULL AND owner_user_id IS NULL).
-- - NEVER delete the demo site ('00000000-0000-0000-0000-000000000001').
-- - NEVER delete permanent registered user sites (where owner_user_id IS NOT NULL), regardless of age.
-- - Minimum retention cutoff is strictly enforced at 31 days (GREATEST(p_max_age_interval, INTERVAL '31 days')).
CREATE OR REPLACE FUNCTION public.cleanup_expired_visitor_sandboxes(
    p_max_age_interval INTERVAL DEFAULT INTERVAL '31 days'
)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_purged INTEGER;
BEGIN
    DELETE FROM public.sites
     WHERE owner_session_id IS NOT NULL
       AND owner_user_id IS NULL
       AND id <> '00000000-0000-0000-0000-000000000001'::UUID
       AND updated_at < (NOW() - GREATEST(p_max_age_interval, INTERVAL '31 days'));

    GET DIAGNOSTICS v_purged = ROW_COUNT;
    RETURN v_purged;
END;
$$;

-- 7. Lock down execution permissions: strictly restricted to service_role.
REVOKE ALL ON FUNCTION
    public.cleanup_expired_visitor_sandboxes(INTERVAL)
    FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION
    public.cleanup_expired_visitor_sandboxes(INTERVAL)
    TO service_role;
