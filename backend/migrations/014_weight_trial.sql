-- 召回权重版次管理与同次搜料新旧权重对照
-- 1) 权重版次：每套通道权重作为一个不可变版次保存；全局至多一个 active。
CREATE TABLE recall_weight_versions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    label text NOT NULL,
    weights jsonb NOT NULL CHECK (jsonb_typeof(weights) = 'object'),
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'retired')),
    is_baseline boolean NOT NULL DEFAULT false,
    note text,
    created_by text,
    created_at timestamptz NOT NULL DEFAULT now(),
    activated_at timestamptz
);

-- 切换在一个事务内完成：先把旧 active 置为 retired，再把目标置为 active；
-- 任何一步失败整体回滚，旧版继续生效。
CREATE UNIQUE INDEX recall_weight_versions_active_one
    ON recall_weight_versions ((1)) WHERE status = 'active';

-- 现行 README 口径权重（exact 1.2 / substitution 0.9 / nearby 0.8）作为旧版锚点。
INSERT INTO recall_weight_versions(code, label, weights, status, is_baseline, note, activated_at)
VALUES (
    'LEGACY',
    '旧版权重 · 完全规格 1.2 / 批准替代 0.9 / 距离 0.8',
    '{"exact": 1.2, "substitution": 0.9, "nearby": 0.8}'::jsonb,
    'active',
    true,
    '《召回口径》固定权重，是新旧对照的旧版锚点；切换失败或未指定旧版时均使用该版。',
    now()
)
ON CONFLICT (code) DO NOTHING;

-- 正式召回榜记录排队时钉住的权重版次，保证切换前排队的搜料晚出榜仍用原权重。
ALTER TABLE recall_runs
    ADD COLUMN IF NOT EXISTS weight_version_id bigint
        REFERENCES recall_weight_versions(id),
    ADD COLUMN IF NOT EXISTS weight_version_code text,
    ADD COLUMN IF NOT EXISTS weights jsonb
        CHECK (weights IS NULL OR jsonb_typeof(weights) = 'object');

-- 2) 对照任务：一次搜料一条，排队时冻结盘存、替代资格与两套权重/版次。
CREATE TABLE recall_comparisons (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    requisition_code text NOT NULL REFERENCES work_requisitions(code),
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    baseline_version_id bigint REFERENCES recall_weight_versions(id),
    candidate_version_id bigint REFERENCES recall_weight_versions(id),
    baseline_version_code text NOT NULL,
    baseline_version_label text NOT NULL,
    baseline_weights jsonb NOT NULL CHECK (jsonb_typeof(baseline_weights) = 'object'),
    candidate_version_code text NOT NULL,
    candidate_version_label text NOT NULL,
    candidate_weights jsonb NOT NULL CHECK (jsonb_typeof(candidate_weights) = 'object'),
    requisition_snapshot jsonb NOT NULL CHECK (jsonb_typeof(requisition_snapshot) = 'object'),
    lots_snapshot jsonb NOT NULL CHECK (jsonb_typeof(lots_snapshot) = 'array'),
    substitutions_snapshot jsonb NOT NULL CHECK (jsonb_typeof(substitutions_snapshot) = 'object'),
    job_id bigint REFERENCES jobs(id),
    error text,
    created_by text,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    completed_at timestamptz
);

CREATE INDEX recall_comparisons_by_requisition
    ON recall_comparisons(requisition_code, id DESC);
CREATE INDEX recall_comparisons_pending
    ON recall_comparisons(id) WHERE status IN ('queued', 'running');

-- 3) 两份榜的前二十名候选；每行都带所用版次与权重，结果可直接标清出处。
CREATE TABLE recall_comparison_candidates (
    comparison_id bigint NOT NULL REFERENCES recall_comparisons(id) ON DELETE CASCADE,
    side text NOT NULL CHECK (side IN ('baseline', 'candidate')),
    rank integer NOT NULL CHECK (rank > 0 AND rank <= 20),
    lot_code text NOT NULL,
    spec_code text NOT NULL,
    grade text NOT NULL,
    score double precision NOT NULL CHECK (score >= 0),
    distance_km double precision NOT NULL CHECK (distance_km >= 0),
    observed_units integer NOT NULL CHECK (observed_units > 0),
    channels jsonb NOT NULL CHECK (jsonb_typeof(channels) = 'object'),
    version_code text NOT NULL,
    version_label text NOT NULL,
    weights jsonb NOT NULL CHECK (jsonb_typeof(weights) = 'object'),
    PRIMARY KEY (comparison_id, side, rank),
    UNIQUE (comparison_id, side, lot_code)
);

CREATE INDEX recall_comparison_candidates_lot
    ON recall_comparison_candidates(comparison_id, lot_code);
