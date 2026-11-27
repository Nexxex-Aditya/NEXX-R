-- NEXX-R schema (baseline). Idempotent: safe to run on every startup.
-- The dual knowledge graph lives here: the asset graph (what the sandboxed artifact
-- IS) and the exploration graph (what was tried, with what result and why), linked by
-- anchors. Incremental changes go in db/migrations/*.sql, never by editing this file's
-- existing objects.

-- ---------------------------------------------------------------- bookkeeping
CREATE TABLE IF NOT EXISTS schema_migrations (
    name       TEXT PRIMARY KEY,
    sha256     TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ------------------------------------------------------------------- tenancy
CREATE TABLE IF NOT EXISTS organizations (
    id         BIGSERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_org_status CHECK (status IN ('pending','active','suspended'))
);

-- An uploaded, ownership-verified thing under test. One per upload.
CREATE TABLE IF NOT EXISTS artifacts (
    id           BIGSERIAL PRIMARY KEY,
    org_id       BIGINT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL,
    digest       TEXT NOT NULL,
    verification TEXT NOT NULL DEFAULT 'pending',
    metadata     JSONB NOT NULL DEFAULT '{}',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_artifact_kind CHECK (kind IN ('code','app','model','mixed')),
    CONSTRAINT ck_artifact_verification CHECK (verification IN ('pending','verified','rejected'))
);

-- --------------------------------------------------------------- asset graph
-- Components/surfaces of one artifact. Parentage + dedup are computed by the store;
-- agents submit raw observations only. dedup_key makes a merge idempotent per artifact.
CREATE TABLE IF NOT EXISTS assets (
    id          BIGSERIAL PRIMARY KEY,
    artifact_id BIGINT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,
    value       TEXT NOT NULL,
    parent_id   BIGINT REFERENCES assets(id) ON DELETE SET NULL,
    fingerprint JSONB NOT NULL DEFAULT '{}',
    dedup_key   TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_asset_dedup UNIQUE (artifact_id, dedup_key)
);
CREATE INDEX IF NOT EXISTS ix_assets_artifact ON assets(artifact_id);
CREATE INDEX IF NOT EXISTS ix_assets_parent ON assets(parent_id);

-- ----------------------------------------------------------- analysis tasks
CREATE TABLE IF NOT EXISTS tasks (
    id          BIGSERIAL PRIMARY KEY,
    org_id      BIGINT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    artifact_id BIGINT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
    goal        TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'created',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_task_status CHECK (status IN ('created','running','paused','done','failed','timeout','stopped'))
);

-- --------------------------------------------------------- exploration graph
CREATE TABLE IF NOT EXISTS explorations (
    id         BIGSERIAL PRIMARY KEY,
    task_id    BIGINT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS exploration_nodes (
    id             BIGSERIAL PRIMARY KEY,
    exploration_id BIGINT NOT NULL REFERENCES explorations(id) ON DELETE CASCADE,
    kind           TEXT NOT NULL,
    payload        JSONB NOT NULL DEFAULT '{}',
    priority       INT  NOT NULL DEFAULT 0,
    state          TEXT NOT NULL DEFAULT 'open',
    origin         TEXT,
    owner          TEXT,
    blocked_reason TEXT,
    -- claim/heartbeat for single-worker intent execution
    claim_token    TEXT,
    claimed_at     TIMESTAMPTZ,
    heartbeat_at   TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at   TIMESTAMPTZ,
    CONSTRAINT ck_node_kind CHECK (kind IN ('begin','goal','intent','fact','finding','hint','digest')),
    CONSTRAINT ck_node_state CHECK (
        (kind = 'begin'   AND state IN ('open')) OR
        (kind = 'intent'  AND state IN ('open','running','paused','done','blocked','exhausted','stopped','deleted')) OR
        (kind = 'goal'    AND state IN ('open','met','abandoned')) OR
        (kind = 'fact'    AND state IN ('confirmed','dismissed','origin')) OR
        (kind = 'finding' AND state IN ('confirmed','dismissed')) OR
        (kind = 'hint'    AND state IN ('active','consumed')) OR
        (kind = 'digest'  AND state IN ('active','superseded'))
    )
);
CREATE INDEX IF NOT EXISTS ix_nodes_exploration ON exploration_nodes(exploration_id);
CREATE INDEX IF NOT EXISTS ix_nodes_frontier ON exploration_nodes(exploration_id, kind, state, priority DESC);

CREATE TABLE IF NOT EXISTS exploration_edges (
    id             BIGSERIAL PRIMARY KEY,
    exploration_id BIGINT NOT NULL REFERENCES explorations(id) ON DELETE CASCADE,
    src_id         BIGINT NOT NULL REFERENCES exploration_nodes(id) ON DELETE CASCADE,
    dst_id         BIGINT NOT NULL REFERENCES exploration_nodes(id) ON DELETE CASCADE,
    kind           TEXT NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_edge_kind CHECK (kind IN ('spawns','yields','derived_from','proves')),
    CONSTRAINT uq_edge UNIQUE (src_id, dst_id, kind)
);

-- Anchors tie a node (intent/fact/finding) to the asset surfaces that justify it.
CREATE TABLE IF NOT EXISTS exploration_anchors (
    node_id  BIGINT NOT NULL REFERENCES exploration_nodes(id) ON DELETE CASCADE,
    asset_id BIGINT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    PRIMARY KEY (node_id, asset_id)
);

-- ------------------------------------------------------------------ findings
CREATE TABLE IF NOT EXISTS findings (
    id         BIGSERIAL PRIMARY KEY,
    task_id    BIGINT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    node_id    BIGINT REFERENCES exploration_nodes(id) ON DELETE SET NULL,
    summary    TEXT NOT NULL,
    severity   TEXT NOT NULL DEFAULT 'info',
    vuln_class TEXT NOT NULL DEFAULT '',
    status     TEXT NOT NULL DEFAULT 'pending',
    poe_level  TEXT NOT NULL DEFAULT '',
    dedup_key  TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_finding_severity CHECK (severity IN ('info','low','medium','high','critical')),
    CONSTRAINT ck_finding_status CHECK (status IN ('pending','in_progress','confirmed','false_positive','duplicate','ignored','risk_accepted','resolved','fixed')),
    CONSTRAINT uq_finding_dedup UNIQUE (task_id, dedup_key)
);

CREATE TABLE IF NOT EXISTS finding_assets (
    finding_id BIGINT NOT NULL REFERENCES findings(id) ON DELETE CASCADE,
    asset_id   BIGINT NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    PRIMARY KEY (finding_id, asset_id)
);

-- ------------------------------------------------------------------ activity
CREATE TABLE IF NOT EXISTS activity (
    id         BIGSERIAL PRIMARY KEY,
    task_id    BIGINT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    node_id    BIGINT REFERENCES exploration_nodes(id) ON DELETE SET NULL,
    worker     TEXT NOT NULL DEFAULT '',
    kind       TEXT NOT NULL DEFAULT 'text',
    summary    TEXT NOT NULL DEFAULT '',
    detail     TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_activity_task ON activity(task_id, id);
