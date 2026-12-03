from core.errors import DomainError
from domain.recall import record_recall


def run(conn, kind, payload):
    if kind != "paving:recall":
        raise DomainError(400, "未知的铺装余料任务")
    return record_recall(conn, payload["code"])
