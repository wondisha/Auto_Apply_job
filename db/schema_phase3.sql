-- Phase 3: Agentic Automation, Approval Queue & Mobile Push Tokens

-- 1. DEVICE TOKENS (Expo Push Notifications)
CREATE TABLE device_tokens (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expo_push_token TEXT NOT NULL UNIQUE,
    platform        TEXT CHECK (platform IN ('ios', 'android', 'web')),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_device_tokens_user_id ON device_tokens(user_id);

-- 2. SEARCH SCHEDULES (Weekday automated JSearch discovery)
CREATE TABLE search_schedules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    query           TEXT NOT NULL,
    date_posted     TEXT NOT NULL DEFAULT 'today',
    min_match_score NUMERIC(5,2) NOT NULL DEFAULT 75.00,
    cron_expression TEXT NOT NULL DEFAULT '0 8 * * 1-5',
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    last_run_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_search_schedules_user_id ON search_schedules(user_id);

-- 3. APPROVAL QUEUE (Human-in-the-loop resume customization & apply flow)
CREATE TABLE approval_queue (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id          UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    resume_id       UUID REFERENCES resumes(id) ON DELETE SET NULL,
    status          TEXT NOT NULL DEFAULT 'queued'
                    CHECK (status IN (
                        'queued', 'customizing', 'pending_approval',
                        'approved', 'rejected', 'applied', 'failed'
                    )),
    tailored_notes  TEXT,
    error_message   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, job_id)
);

CREATE INDEX idx_approval_queue_user_status ON approval_queue(user_id, status);

-- UPDATED_AT TRIGGERS
CREATE TRIGGER trg_device_tokens_updated_at    BEFORE UPDATE ON device_tokens    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_search_schedules_updated_at BEFORE UPDATE ON search_schedules FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER trg_approval_queue_updated_at   BEFORE UPDATE ON approval_queue   FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ROW-LEVEL SECURITY (RLS)
ALTER TABLE device_tokens    ENABLE ROW LEVEL SECURITY;
ALTER TABLE search_schedules ENABLE ROW LEVEL SECURITY;
ALTER TABLE approval_queue   ENABLE ROW LEVEL SECURITY;

CREATE POLICY device_tokens_tenant_isolation ON device_tokens
    USING (user_id = current_setting('app.current_user_id', true)::uuid);

CREATE POLICY search_schedules_tenant_isolation ON search_schedules
    USING (user_id = current_setting('app.current_user_id', true)::uuid);

CREATE POLICY approval_queue_tenant_isolation ON approval_queue
    USING (user_id = current_setting('app.current_user_id', true)::uuid);
