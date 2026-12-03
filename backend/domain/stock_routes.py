from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import compatibility, inventory
from domain.contracts import Code, LotIntake, LotRecount, SubstitutionReview

stock = APIRouter(prefix="/stock", tags=["余料库"])
substitution = APIRouter(prefix="/substitutions", tags=["替代资格"])


@stock.get("/catalog")
def read_catalog(_=Depends(allow())):
    with transaction() as conn:
        return inventory.catalog(conn)


@stock.get("/lots")
def read_lots(_=Depends(allow())):
    with transaction() as conn:
        return {"lots": inventory.listed_lots(conn)}


@stock.post("/lots", status_code=201)
def intake(payload: LotIntake, _=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return inventory.receive(conn, payload.model_dump(mode="json"))


@stock.post("/lots/{code}/recount")
def physical_recount(code: Code, payload: LotRecount, _=Depends(allow("admin"))):
    with transaction() as conn:
        return inventory.recount(
            conn, code, payload.expected_available_units, payload.observed_units, payload.note
        )


@substitution.get("")
def list_substitutions(_=Depends(allow())):
    with transaction() as conn:
        return {"rules": compatibility.rules(conn)}


@substitution.post("/review")
def submit_decision(payload: SubstitutionReview, _=Depends(allow("admin"))):
    with transaction() as conn:
        return compatibility.review(conn, payload.model_dump(mode="json"))
