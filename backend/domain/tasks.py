from core.errors import DomainError
from domain import comparison
from domain.recall import record_recall


def run(conn, kind, payload):
    if kind == "paving:recall":
        return record_recall(
            conn,
            payload["code"],
            weights=payload.get("weights"),
            weight_version_id=payload.get("weight_version_id"),
            weight_version_code=payload.get("weight_version_code"),
        )
    if kind == comparison.COMPARISON_JOB_KIND:
        return comparison.run_comparison(conn, payload["comparison_id"])
    raise DomainError(400, "未知的铺装余料任务")
