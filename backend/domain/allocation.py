from core.errors import DomainError
from domain.compatibility import verify_current
from domain.inventory import lot_at_yard
from domain.recall import distance_km
from domain.requisition import get_work, require_open


def dispatch(conn, requisition_code, run_id, lot_code):
    work = get_work(conn, requisition_code, lock=True)
    require_open(work)
    current = conn.execute("""
        SELECT id FROM recall_runs WHERE requisition_code=%s ORDER BY id DESC LIMIT 1
    """, (requisition_code,)).fetchone()
    if current is None or current["id"] != run_id:
        raise DomainError(409, "需使用该需料单最新的召回批次")
    candidate = conn.execute("""
        SELECT 1 FROM recall_candidates WHERE run_id=%s AND lot_code=%s
    """, (run_id, lot_code)).fetchone()
    if candidate is None:
        raise DomainError(409, "该余料批次未进入召回候选")

    lot = lot_at_yard(conn, lot_code, lock=True)
    verify_current(conn, work, lot)
    if lot["grade"] > work["min_grade"] or distance_km(work, lot) > work["radius_km"]:
        raise DomainError(409, "批次已不满足需料单的分级或距离要求")
    if lot["available_units"] < work["needed_units"]:
        raise DomainError(409, "现场可用片数已不足，请重新召回")

    quantity = work["needed_units"]
    conn.execute("UPDATE salvage_lots SET available_units=available_units-%s WHERE code=%s", (quantity, lot_code))
    conn.execute("UPDATE work_requisitions SET state='allocated' WHERE code=%s", (requisition_code,))
    return conn.execute("""
        INSERT INTO yard_allocations(requisition_code,run_id,lot_code,quantity,destination)
        VALUES (%s,%s,%s,%s,%s) RETURNING *
    """, (requisition_code, run_id, lot_code, quantity, work["site_name"])).fetchone()


def read_dispatch(conn, code):
    get_work(conn, code)
    row = conn.execute("SELECT * FROM yard_allocations WHERE requisition_code=%s", (code,)).fetchone()
    if row is None:
        raise DomainError(404, "需料单尚未锁定调拨")
    return row
