"""召回权重版次切换与新旧前二十名对照的 HTTP 入口。

主资源命名：
- ``/recall-weight-versions``：权重版次列表 / 建版 / 切换 / 详情；
- ``/recall-comparisons``：同一次搜料的新旧双榜对照（排队即冻结）。

同时提供题目与既有接口风格可能使用的别名路径（``/recall-weights``、
``/weight-comparisons``、``/requisitions/{code}/weight-comparison(s)``），
响应中同时给出 old/new 与 baseline/candidate 两套侧名。
"""

from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from domain import comparison, weights
from domain.contracts import ComparisonInput, Code, WeightSwitchInput, WeightVersionInput

router = APIRouter(tags=["召回权重对照"])


def _pick(*values):
    for value in values:
        if value is not None and str(value).strip() != "":
            return value
    return None


def _ref(value):
    return str(value) if value is not None else None


def normalize_comparison_input(payload: ComparisonInput | None, path_code: str | None = None) -> dict:
    data = payload.model_dump(exclude_none=True) if payload is not None else {}
    requisition_code = path_code or _pick(
        data.get("requisition_code"), data.get("requisition"),
        data.get("search_code"), data.get("code"),
    )
    baseline = _pick(
        data.get("baseline_version"), data.get("old_version"),
        data.get("baseline"), data.get("old"),
        data.get("baseline_version_id"), data.get("old_version_id"),
    )
    candidate = _pick(
        data.get("candidate_version"), data.get("new_version"),
        data.get("candidate"), data.get("new"),
        data.get("candidate_version_id"), data.get("new_version_id"),
    )
    return {
        "requisition_code": requisition_code,
        "baseline_version": _ref(baseline),
        "candidate_version": _ref(candidate),
    }


# ---------------------------------------------------------------- 权重版次

@router.get("/recall-weight-versions")
@router.get("/recall-weights")
def list_weight_versions(_user=Depends(allow())):
    with transaction() as conn:
        return {"versions": weights.list_versions(conn)}


@router.post("/recall-weight-versions", status_code=201)
@router.post("/recall-weights", status_code=201)
def create_weight_version(payload: WeightVersionInput, user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return weights.create_version(conn, payload.model_dump(exclude_none=True), user["username"])


@router.get("/recall-weight-versions/{ref}")
@router.get("/recall-weights/{ref}")
def get_weight_version(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        return {"version": weights.get_version_detail(conn, ref)}


@router.put("/recall-weight-versions/{ref}")
@router.patch("/recall-weight-versions/{ref}")
@router.put("/recall-weights/{ref}")
@router.patch("/recall-weights/{ref}")
def update_weight_version(ref: str, payload: WeightVersionInput,
                         _user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return weights.update_version(conn, ref, payload.model_dump(exclude_none=True))


@router.post("/recall-weight-versions/{ref}/activate")
@router.post("/recall-weights/{ref}/activate")
def activate_weight_version(ref: str, user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return weights.activate_version(conn, ref, user["username"])


@router.post("/recall-weight-versions/switch")
@router.post("/recall-weights/switch")
@router.post("/recall-weight-versions/activate")
@router.post("/recall-weights/activate")
def switch_weight_version(payload: WeightSwitchInput | None = None,
                           user=Depends(allow("admin", "operator"))):
    data = payload.model_dump(exclude_none=True) if payload is not None else {}
    ref = _pick(data.get("version"), data.get("ref"), data.get("code"),
                data.get("version_id"), data.get("id"))
    with transaction() as conn:
        return weights.activate_version(conn, ref, user["username"])


# ---------------------------------------------------------------- 对照任务

@router.post("/recall-comparisons", status_code=202)
@router.post("/weight-comparisons", status_code=202)
def create_recall_comparison(payload: ComparisonInput | None = None,
                             user=Depends(allow("admin", "operator"))):
    values = normalize_comparison_input(payload)
    with transaction() as conn:
        return comparison.create_comparison(conn, values, user["username"])


@router.get("/recall-comparisons")
@router.get("/weight-comparisons")
def list_recall_comparisons(
    requisition_code: str | None = Query(default=None),
    _user=Depends(allow()),
):
    with transaction() as conn:
        return {"comparisons": comparison.list_comparisons(conn, requisition_code)}


@router.get("/recall-comparisons/{comparison_id}")
@router.get("/weight-comparisons/{comparison_id}")
def get_recall_comparison(comparison_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return comparison.load_comparison(conn, comparison_id)


@router.post("/recall-comparisons/{comparison_id}/resume")
@router.post("/weight-comparisons/{comparison_id}/resume")
def resume_recall_comparison(comparison_id: int, user=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return comparison.resume_comparison(conn, comparison_id, user["username"])


# ------------------------------------------- 挂在需料单下的对照别名入口

@router.post("/requisitions/{code}/weight-comparison", status_code=202)
@router.post("/requisitions/{code}/weight-comparisons", status_code=202)
def create_requisition_comparison(
    code: Code,
    payload: ComparisonInput | None = None,
    user=Depends(allow("admin", "operator")),
):
    values = normalize_comparison_input(payload, path_code=code)
    with transaction() as conn:
        return comparison.create_comparison(conn, values, user["username"])


@router.get("/requisitions/{code}/weight-comparisons")
def list_requisition_comparisons(code: Code, _user=Depends(allow())):
    with transaction() as conn:
        return {"comparisons": comparison.list_comparisons(conn, code)}
