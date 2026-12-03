from fastapi import APIRouter, Depends, Path

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain import allocation, recall, requisition, weights
from domain.contracts import AllocationInput, Code, RequisitionInput

orders = APIRouter(prefix="/requisitions", tags=["工程需料与调拨"])
runs = APIRouter(prefix="/recall-runs", tags=["多路召回"])


@orders.get("")
def list_requisitions(_=Depends(allow())):
    with transaction() as conn:
        return {"requisitions": requisition.list_work(conn)}


@orders.post("", status_code=201)
def submit_order(payload: RequisitionInput, _=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return requisition.create_work(conn, payload.model_dump(mode="json"))


@orders.get("/{code}")
def view_work(code: Code, _=Depends(allow())):
    with transaction() as conn:
        return requisition.get_work(conn, code)


@orders.post("/{code}/recall", status_code=202)
def recall_stock(code: Code, _=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        requisition.require_open(requisition.get_work(conn, code, lock=True))
        # 排队即钉住当前生效权重版次：切换权重不影响已排队搜料的出榜口径。
        pinned = weights.pin_for_recall(conn)
        return enqueue(conn, "paving:recall", {"code": code, **pinned})


@orders.get("/{code}/recall-runs")
def previous_recalls(code: Code, _=Depends(allow())):
    with transaction() as conn:
        return {"runs": recall.list_runs(conn, code)}


@runs.get("/{run_id}")
def candidate_evidence(run_id: int = Path(gt=0), _=Depends(allow())):
    with transaction() as conn:
        return recall.load_recall(conn, run_id)


@orders.post("/{code}/allocation", status_code=201)
def reserve(code: Code, payload: AllocationInput, _=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return allocation.dispatch(conn, code, payload.run_id, payload.lot_code)


@orders.get("/{code}/allocation")
def dispatch_slip(code: Code, _=Depends(allow())):
    with transaction() as conn:
        return allocation.read_dispatch(conn, code)
