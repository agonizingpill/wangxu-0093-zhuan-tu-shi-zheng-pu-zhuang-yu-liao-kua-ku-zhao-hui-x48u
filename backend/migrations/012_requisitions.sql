CREATE TABLE work_requisitions (
    code text PRIMARY KEY,
    site_name text NOT NULL,
    spec_code text NOT NULL REFERENCES paving_specs(code),
    site_use text NOT NULL CHECK (site_use IN ('walkway', 'vehicle')),
    min_grade text NOT NULL CHECK (min_grade IN ('A', 'B')),
    needed_units integer NOT NULL CHECK (needed_units > 0),
    east_km double precision NOT NULL,
    north_km double precision NOT NULL,
    radius_km double precision NOT NULL CHECK (radius_km > 0),
    state text NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'allocated'))
);
CREATE TABLE recall_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    requisition_code text NOT NULL REFERENCES work_requisitions(code),
    candidate_count integer NOT NULL CHECK (candidate_count >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, requisition_code)
);
CREATE INDEX recall_runs_by_requisition ON recall_runs(requisition_code, id DESC);
CREATE TABLE recall_candidates (
    run_id bigint NOT NULL REFERENCES recall_runs(id),
    lot_code text NOT NULL REFERENCES salvage_lots(code),
    rank integer NOT NULL CHECK (rank > 0),
    score double precision NOT NULL CHECK (score > 0),
    distance_km double precision NOT NULL CHECK (distance_km >= 0),
    observed_units integer NOT NULL CHECK (observed_units > 0),
    channels jsonb NOT NULL CHECK (jsonb_typeof(channels) = 'object'),
    PRIMARY KEY (run_id, lot_code),
    UNIQUE (run_id, rank)
);
