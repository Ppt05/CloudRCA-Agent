CREATE TABLE IF NOT EXISTS schema_version (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS incident (
    id uuid PRIMARY KEY,
    description text NOT NULL,
    service text,
    source text NOT NULL DEFAULT 'manual' CHECK (source = 'manual'),
    status text NOT NULL CHECK (status IN ('queued','running','completed','partial','failed','interrupted','cancelled')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS investigation (
    id uuid PRIMARY KEY,
    incident_id uuid NOT NULL REFERENCES incident(id) ON DELETE CASCADE,
    status text NOT NULL CHECK (status IN ('queued','running','completed','partial','failed','interrupted','cancelled')),
    mode text NOT NULL DEFAULT 'replay' CHECK (mode = 'replay'),
    input_snapshot jsonb NOT NULL,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS investigation_queue ON investigation(created_at, id) WHERE status = 'queued';
CREATE UNIQUE INDEX IF NOT EXISTS investigation_one_active ON investigation(incident_id) WHERE status IN ('queued','running');
CREATE TABLE IF NOT EXISTS investigation_event (
    id bigserial PRIMARY KEY,
    investigation_id uuid NOT NULL REFERENCES investigation(id) ON DELETE CASCADE,
    action text NOT NULL,
    summary text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS correlation_result (
    investigation_id uuid PRIMARY KEY REFERENCES investigation(id) ON DELETE CASCADE,
    payload jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence (
    investigation_id uuid NOT NULL REFERENCES investigation(id) ON DELETE CASCADE,
    evidence_id text NOT NULL,
    source text NOT NULL,
    snapshot jsonb NOT NULL,
    PRIMARY KEY (investigation_id, evidence_id)
);
INSERT INTO schema_version(version) VALUES (1) ON CONFLICT DO NOTHING;
