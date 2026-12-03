from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{1,31}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=180)]
Coordinate = Annotated[float, Field(ge=-500, le=500)]


class SiteUse(StrEnum):
    WALKWAY = "walkway"
    VEHICLE = "vehicle"


class Grade(StrEnum):
    A = "A"
    B = "B"


class RuleState(StrEnum):
    APPROVED = "approved"
    REVOKED = "revoked"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LotIntake(Input):
    code: Code
    yard_code: Code
    spec_code: Code
    grade: Grade
    available_units: Annotated[int, Field(ge=0, le=100_000)]
    source_work: Text


class LotRecount(Input):
    expected_available_units: Annotated[int, Field(ge=0, le=100_000)]
    observed_units: Annotated[int, Field(ge=0, le=100_000)]
    note: Text


class SubstitutionReview(Input):
    requested_spec: Code
    offered_spec: Code
    site_use: SiteUse
    state: RuleState
    preference: Annotated[int, Field(ge=1, le=5)]
    rationale: Text


class RequisitionInput(Input):
    code: Code
    site_name: Text
    spec_code: Code
    site_use: SiteUse
    min_grade: Grade
    needed_units: Annotated[int, Field(gt=0, le=100_000)]
    east_km: Coordinate
    north_km: Coordinate
    radius_km: Annotated[float, Field(gt=0, le=150)]


class AllocationInput(Input):
    run_id: Annotated[int, Field(gt=0)]
    lot_code: Code
