CREATE TABLE paving_specs (
    code text PRIMARY KEY,
    label text NOT NULL,
    material text NOT NULL,
    length_mm integer NOT NULL CHECK (length_mm > 0),
    width_mm integer NOT NULL CHECK (width_mm > 0),
    depth_mm integer NOT NULL CHECK (depth_mm > 0),
    finish text NOT NULL,
    UNIQUE (material, length_mm, width_mm, depth_mm, finish)
);
CREATE TABLE stock_yards (
    code text PRIMARY KEY,
    label text NOT NULL,
    east_km double precision NOT NULL,
    north_km double precision NOT NULL
);
CREATE TABLE salvage_lots (
    code text PRIMARY KEY,
    yard_code text NOT NULL REFERENCES stock_yards(code),
    spec_code text NOT NULL REFERENCES paving_specs(code),
    grade text NOT NULL CHECK (grade IN ('A', 'B')),
    available_units integer NOT NULL CHECK (available_units >= 0),
    source_work text NOT NULL,
    last_count_note text
);
CREATE INDEX salvage_lots_by_spec ON salvage_lots(spec_code, available_units);
