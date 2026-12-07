ALTER TABLE investigation DROP CONSTRAINT IF EXISTS investigation_mode_check;
ALTER TABLE investigation ADD CONSTRAINT investigation_mode_check CHECK (mode IN ('snapshot','record','replay'));
ALTER TABLE investigation ADD COLUMN IF NOT EXISTS replay_of uuid REFERENCES investigation(id);
CREATE TABLE IF NOT EXISTS rca_report (
    investigation_id uuid PRIMARY KEY REFERENCES investigation(id) ON DELETE CASCADE,
    payload jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_call (
    id bigserial PRIMARY KEY,
    investigation_id uuid NOT NULL REFERENCES investigation(id) ON DELETE CASCADE,
    role text NOT NULL,
    request_hash text NOT NULL,
    response jsonb,
    usage jsonb NOT NULL,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS app_user (
    email text PRIMARY KEY,
    password_hash text NOT NULL
);
CREATE TABLE IF NOT EXISTS app_session (
    token_hash text PRIMARY KEY,
    email text NOT NULL REFERENCES app_user(email),
    expires_at timestamptz NOT NULL DEFAULT (now() + interval '8 hours')
);
INSERT INTO schema_version(version) VALUES (2) ON CONFLICT DO NOTHING;
