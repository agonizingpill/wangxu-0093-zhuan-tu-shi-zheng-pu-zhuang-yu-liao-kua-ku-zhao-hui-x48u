CREATE TABLE substitution_rules (
    requested_spec text NOT NULL REFERENCES paving_specs(code),
    offered_spec text NOT NULL REFERENCES paving_specs(code),
    site_use text NOT NULL CHECK (site_use IN ('walkway', 'vehicle')),
    state text NOT NULL CHECK (state IN ('approved', 'revoked')),
    preference smallint NOT NULL CHECK (preference BETWEEN 1 AND 5),
    rationale text NOT NULL,
    PRIMARY KEY (requested_spec, offered_spec, site_use),
    CHECK (requested_spec <> offered_spec)
);
