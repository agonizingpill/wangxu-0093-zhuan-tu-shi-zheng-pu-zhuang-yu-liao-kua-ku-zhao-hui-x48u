from math import hypot

from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain.compatibility import approved_for
from domain.requisition import get_work, require_open
from domain.weights import LEGACY_WEIGHTS, normalize_weights

CHANNEL_WEIGHTS = dict(LEGACY_WEIGHTS)
RRF_K = 20
CHANNEL_LIMIT = 40
RESULT_LIMIT = 20


def distance_km(requisition, lot):
    return hypot(requisition["east_km"] - lot["east_km"], requisition["north_km"] - lot["north_km"])


def qualified_lots(conn, work, permitted_specs):
    rows = conn.execute("""
        SELECT lot.code,lot.spec_code,lot.grade,lot.available_units,yard.east_km,yard.north_km
        FROM salvage_lots lot JOIN stock_yards yard ON yard.code=lot.yard_code
        WHERE lot.available_units >= %s AND lot.grade <= %s AND lot.spec_code = ANY(%s)
    """, (work["needed_units"], work["min_grade"], sorted(permitted_specs))).fetchall()
    qualified = []
    for lot in rows:
        distance = distance_km(work, lot)
        if distance <= work["radius_km"]:
            qualified.append({**lot, "distance_km": distance})
    return qualified


def fused_rank(lots, requested, alternatives, weights=None):
    channel_weights = normalize_weights(weights) if weights is not None else dict(CHANNEL_WEIGHTS)
    exact = [lot for lot in lots if lot["spec_code"] == requested]
    substitute = [lot for lot in lots if lot["spec_code"] in alternatives]
    ranks = {
        "exact": sorted(exact, key=lambda lot: (lot["grade"], -lot["available_units"], lot["code"])),
        "substitution": sorted(substitute, key=lambda lot: (
            alternatives[lot["spec_code"]], lot["grade"], -lot["available_units"], lot["code"])),
        "nearby": sorted(lots, key=lambda lot: (lot["distance_km"], lot["code"])),
    }
    evidence = {lot["code"]: {} for lot in lots}
    scores = {lot["code"]: 0.0 for lot in lots}
    for channel, ranking in ranks.items():
        for rank, lot in enumerate(ranking[:CHANNEL_LIMIT], 1):
            evidence[lot["code"]][channel] = rank
            scores[lot["code"]] += channel_weights[channel] / (RRF_K + rank)
    eligible = [lot for lot in lots if evidence[lot["code"]]]
    ordered = sorted(eligible, key=lambda lot: (-scores[lot["code"]], lot["distance_km"], lot["code"]))
    return [
        {**lot, "score": scores[lot["code"]], "channels": evidence[lot["code"]]}
        for lot in ordered[:RESULT_LIMIT]
    ]


def record_recall(conn, requisition_code, *, weights=None, weight_version_id=None,
                  weight_version_code=None):
    work = get_work(conn, requisition_code, lock=True)
    require_open(work)
    alternatives = approved_for(conn, work)
    lots = qualified_lots(conn, work, {work["spec_code"], *alternatives})
    effective_weights = normalize_weights(weights) if weights is not None else dict(CHANNEL_WEIGHTS)
    version_code = weight_version_code or ("LEGACY" if weights is None else None)
    ranked = fused_rank(lots, work["spec_code"], alternatives, effective_weights)
    run = conn.execute("""
        INSERT INTO recall_runs(
            requisition_code,candidate_count,weight_version_id,weight_version_code,weights)
        VALUES (%s,%s,%s,%s,%s) RETURNING id,candidate_count
    """, (
        requisition_code, len(ranked), weight_version_id, version_code,
        Jsonb(effective_weights),
    )).fetchone()
    for rank, lot in enumerate(ranked, start=1):
        conn.execute("""
            INSERT INTO recall_candidates(run_id, lot_code, rank, score, distance_km, observed_units, channels)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (run["id"], lot["code"], rank, lot["score"], lot["distance_km"], lot["available_units"],
              Jsonb(lot["channels"])))
    return {"run_id": run["id"], "requisition_code": requisition_code, **run}


def list_runs(conn, code):
    get_work(conn, code)
    return conn.execute("""
        SELECT * FROM recall_runs WHERE requisition_code=%s ORDER BY id DESC
    """, (code,)).fetchall()


def load_recall(conn, run_id):
    run = conn.execute("SELECT * FROM recall_runs WHERE id=%s", (run_id,)).fetchone()
    if run is None:
        raise DomainError(404, "召回批次不存在")
    candidates = conn.execute("""
        SELECT candidate.*, lot.spec_code, lot.yard_code, lot.grade
        FROM recall_candidates candidate JOIN salvage_lots lot ON lot.code=candidate.lot_code
        WHERE candidate.run_id=%s ORDER BY candidate.rank
    """, (run_id,)).fetchall()
    return {"run": run, "candidates": candidates}
