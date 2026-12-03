CREATE TABLE yard_allocations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    requisition_code text NOT NULL UNIQUE REFERENCES work_requisitions(code),
    run_id bigint NOT NULL,
    lot_code text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    destination text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (run_id, requisition_code) REFERENCES recall_runs(id, requisition_code),
    FOREIGN KEY (run_id, lot_code) REFERENCES recall_candidates(run_id, lot_code)
);
