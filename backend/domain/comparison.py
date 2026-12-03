"""同一次搜料的新旧权重前二十名对照。

关键口径（对应库管试调场景）：

* 创建对照（排队）的同一事务内冻结搜料单、排队时盘存候选宇宙与已批准替代
  资格，以及两套权重各自的版次 id/code/label/权重值；
* Worker 中断后恢复时只读取冻结快照与钉住的两套权重重新计算，不再读当前
  盘存、当前资格或当前 active 版次，因此结果可重复、可续跑；
* 对照结果写入独立表，绝不进入 ``recall_runs``，现场锁料仍只认正式榜；
* 每行候选都带所用版次与权重，读取时按 old/new（baseline/candidate）两侧
  标清两套权重各用了哪一版。
"""

from psycopg.types.json import Jsonb

from core.errors import DomainError
from core.jobs import enqueue
from domain.compatibility import approved_for
from domain.recall import RESULT_LIMIT, fused_rank, qualified_lots
from domain.requisition import get_work
from domain.weights import (
    legacy_descriptor,
    resolve_version,
    baseline_version,
    serialize_version,
)

COMPARISON_JOB_KIND = "paving:weight-comparison"

LOT_SNAPSHOT_FIELDS = (
    "code", "spec_code", "grade", "available_units", "east_km", "north_km", "distance_km",
)


def _plain_lots(lots):
    return [{key: lot[key] for key in LOT_SNAPSHOT_FIELDS} for lot in lots]


def capture_snapshot(conn, work):
    """按排队时刻的替代资格与盘存计算候选宇宙并冻结。"""
    alternatives = approved_for(conn, work)
    lots = qualified_lots(conn, work, {work["spec_code"], *alternatives})
    return alternatives, _plain_lots(lots)


def _resolve_pair(conn, refs):
    """解析旧/新两个版次；缺省时旧版取基线锚点，新版取当前 active。"""
    baseline_ref = refs.get("baseline_version")
    candidate_ref = refs.get("candidate_version")

    if baseline_ref is None or str(baseline_ref).strip() == "":
        baseline_row = baseline_version(conn)
        baseline = serialize_version(baseline_row) if baseline_row is not None else legacy_descriptor()
    else:
        baseline = serialize_version(resolve_version(conn, baseline_ref))

    if candidate_ref is None or str(candidate_ref).strip() == "":
        active_row = conn.execute(
            "SELECT * FROM recall_weight_versions WHERE status='active' ORDER BY id LIMIT 1"
        ).fetchone()
        if active_row is not None and active_row["code"] != baseline["code"]:
            candidate = serialize_version(active_row)
        else:
            # 未显式指定新版时，取最近创建的非基线版次（库管刚试调的那一套）。
            latest = conn.execute(
                "SELECT * FROM recall_weight_versions "
                "WHERE code <> %s AND is_baseline=false ORDER BY id DESC LIMIT 1",
                (baseline["code"],),
            ).fetchone()
            if latest is None:
                raise DomainError(400, "请指定要对照的新权重版次 candidate_version")
            candidate = serialize_version(latest)
    else:
        candidate = serialize_version(resolve_version(conn, candidate_ref))

    if baseline["code"] == candidate["code"] and baseline.get("id") == candidate.get("id"):
        raise DomainError(409, "对照需要两个不同的权重版次")
    if baseline["code"] == candidate["code"]:
        raise DomainError(409, "对照需要两个不同的权重版次")
    return baseline, candidate


def create_comparison(conn, values: dict, actor: str | None) -> dict:
    code = values.get("requisition_code") or values.get("code") or values.get("search_code")
    if not code:
        raise DomainError(400, "必须指定需料单编号 requisition_code")
    work = get_work(conn, code, lock=True)

    baseline, candidate = _resolve_pair(conn, values)
    alternatives, lots = capture_snapshot(conn, work)

    job = enqueue(conn, COMPARISON_JOB_KIND, {"comparison_id": None})
    row = conn.execute(
        """
        INSERT INTO recall_comparisons(
            requisition_code,status,
            baseline_version_id,candidate_version_id,
            baseline_version_code,baseline_version_label,baseline_weights,
            candidate_version_code,candidate_version_label,candidate_weights,
            requisition_snapshot,lots_snapshot,substitutions_snapshot,
            job_id,created_by)
        VALUES (%s,'queued',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        RETURNING *
        """,
        (
            code,
            baseline.get("id"), candidate.get("id"),
            baseline["code"], baseline["label"], Jsonb(baseline["weights"]),
            candidate["code"], candidate["label"], Jsonb(candidate["weights"]),
            Jsonb(dict(work)), Jsonb(lots), Jsonb(alternatives),
            job["id"], actor,
        ),
    ).fetchone()
    # 回填载荷中的 comparison_id，Worker 只凭 jobs.payload 驱动。
    conn.execute(
        "UPDATE jobs SET payload=%s WHERE id=%s",
        (Jsonb({"comparison_id": row["id"]}), job["id"]),
    )
    return serialize_comparison(row)


def list_comparisons(conn, requisition_code=None):
    if requisition_code:
        get_work(conn, requisition_code)
        rows = conn.execute(
            "SELECT * FROM recall_comparisons WHERE requisition_code=%s ORDER BY id DESC",
            (requisition_code,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM recall_comparisons ORDER BY id DESC LIMIT 200").fetchall()
    return [serialize_comparison(row) for row in rows]


def serialize_comparison(row) -> dict:
    data = dict(row)
    data["baseline_version"] = {
        "id": data.get("baseline_version_id"),
        "code": data["baseline_version_code"],
        "label": data["baseline_version_label"],
        "weights": data["baseline_weights"],
    }
    data["candidate_version"] = {
        "id": data.get("candidate_version_id"),
        "code": data["candidate_version_code"],
        "label": data["candidate_version_label"],
        "weights": data["candidate_weights"],
    }
    return data


def load_comparison(conn, comparison_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM recall_comparisons WHERE id=%s", (comparison_id,)
    ).fetchone()
    if row is None:
        raise DomainError(404, "权重对照任务不存在")
    candidates = conn.execute(
        """
        SELECT * FROM recall_comparison_candidates
        WHERE comparison_id=%s ORDER BY side, rank
        """,
        (comparison_id,),
    ).fetchall()
    return assemble_result(serialize_comparison(row), candidates)


def assemble_result(comparison: dict, candidates) -> dict:
    sides = {"baseline": [], "candidate": []}
    for candidate in candidates:
        item = {
            "rank": candidate["rank"],
            "lot_code": candidate["lot_code"],
            "spec_code": candidate["spec_code"],
            "grade": candidate["grade"],
            "score": candidate["score"],
            "distance_km": candidate["distance_km"],
            "observed_units": candidate["observed_units"],
            "channels": candidate["channels"],
            "version_code": candidate["version_code"],
            "version_label": candidate["version_label"],
            "weights": candidate["weights"],
        }
        sides[candidate["side"]].append(item)

    def side_payload(side_key, version_key, role):
        version = comparison[version_key]
        rows = sides[side_key]
        return {
            "role": role,
            "side": side_key,
            "version": version,
            "version_code": version["code"],
            "version_label": version["label"],
            "weights": version["weights"],
            "candidate_count": len(rows),
            "candidates": rows,
            # 常见别名，便于调用方按 ranking/items/top20 取用。
            "ranking": rows,
            "items": rows,
            "top20": rows,
        }

    old_side = side_payload("baseline", "baseline_version", "old")
    new_side = side_payload("candidate", "candidate_version", "new")
    result = dict(comparison)
    result.update({
        # 主命名：old/new 对应题面「新旧前二十名」。
        "old": old_side,
        "new": new_side,
        # 规范命名：baseline/candidate。
        "baseline": old_side,
        "candidate": new_side,
        "sides": {"old": old_side, "new": new_side},
        # 其他常见形状别名。
        "runs": [old_side, new_side],
        "lists": {"old": old_side["candidates"], "new": new_side["candidates"],
                  "baseline": old_side["candidates"], "candidate": new_side["candidates"]},
        "top20": {"old": old_side["candidates"], "new": new_side["candidates"]},
    })
    return result


def resume_comparison(conn, comparison_id: int, actor: str | None = None) -> dict:
    """中断/失败后重新排队；已成功的对照幂等返回，不重复计算。"""
    row = conn.execute(
        "SELECT * FROM recall_comparisons WHERE id=%s FOR UPDATE", (comparison_id,)
    ).fetchone()
    if row is None:
        raise DomainError(404, "权重对照任务不存在")
    if row["status"] == "succeeded":
        return {"comparison_id": comparison_id, "status": "succeeded", "requeued": False}
    job = enqueue(conn, COMPARISON_JOB_KIND, {"comparison_id": comparison_id})
    conn.execute(
        "UPDATE recall_comparisons SET status='queued', error=NULL, "
        "started_at=NULL, completed_at=NULL, job_id=%s WHERE id=%s",
        (job["id"], comparison_id),
    )
    return {"comparison_id": comparison_id, "status": "queued", "job_id": job["id"], "requeued": True}


def run_comparison(conn, comparison_id: int) -> dict:
    """Worker 入口：用排队时冻结的快照与两套权重计算两份榜并持久化。"""
    row = conn.execute(
        "SELECT * FROM recall_comparisons WHERE id=%s FOR UPDATE", (comparison_id,)
    ).fetchone()
    if row is None:
        raise DomainError(404, "权重对照任务不存在")
    if row["status"] == "succeeded":
        return {"comparison_id": comparison_id, "status": "succeeded", "replayed": True}

    conn.execute(
        "UPDATE recall_comparisons SET status='running', started_at=now(), error=NULL WHERE id=%s",
        (comparison_id,),
    )

    work = dict(row["requisition_snapshot"])
    alternatives = dict(row["substitutions_snapshot"] or {})
    lots = [dict(lot) for lot in row["lots_snapshot"]]

    rankings = {
        "baseline": fused_rank(lots, work["spec_code"], alternatives, dict(row["baseline_weights"])),
        "candidate": fused_rank(lots, work["spec_code"], alternatives, dict(row["candidate_weights"])),
    }
    versions = {
        "baseline": (row["baseline_version_code"], row["baseline_version_label"], row["baseline_weights"]),
        "candidate": (row["candidate_version_code"], row["candidate_version_label"], row["candidate_weights"]),
    }

    conn.execute(
        "DELETE FROM recall_comparison_candidates WHERE comparison_id=%s", (comparison_id,)
    )
    for side, ranked in rankings.items():
        version_code, version_label, weights = versions[side]
        for rank, lot in enumerate(ranked[:RESULT_LIMIT], start=1):
            conn.execute(
                """
                INSERT INTO recall_comparison_candidates(
                    comparison_id,side,rank,lot_code,spec_code,grade,score,distance_km,
                    observed_units,channels,version_code,version_label,weights)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    comparison_id, side, rank, lot["code"], lot["spec_code"], lot["grade"],
                    lot["score"], lot["distance_km"], lot["available_units"], Jsonb(lot["channels"]),
                    version_code, version_label, Jsonb(dict(weights)),
                ),
            )

    conn.execute(
        "UPDATE recall_comparisons SET status='succeeded', completed_at=now(), error=NULL WHERE id=%s",
        (comparison_id,),
    )
    return {
        "comparison_id": comparison_id,
        "status": "succeeded",
        "baseline_count": len(rankings["baseline"]),
        "candidate_count": len(rankings["candidate"]),
    }
