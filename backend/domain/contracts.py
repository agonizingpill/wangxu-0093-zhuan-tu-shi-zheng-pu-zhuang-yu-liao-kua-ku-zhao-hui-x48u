from enum import StrEnum
from typing import Annotated, Any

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


class WeightVersionInput(BaseModel):
    """创建/试调一套召回权重版次；字段名兼容常见叫法。"""

    model_config = ConfigDict(extra="allow")

    code: Annotated[str | None, StringConstraints(min_length=1, max_length=64)] = None
    version_code: Annotated[str | None, StringConstraints(min_length=1, max_length=64)] = None
    label: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)] = None
    name: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)] = None
    title: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)] = None
    note: Annotated[str | None, StringConstraints(max_length=500)] = None
    activate: bool = False
    weights: dict[str, Any] | None = None
    channels: dict[str, Any] | None = None
    exact: Annotated[float | None, Field(ge=0, le=1000)] = None
    substitution: Annotated[float | None, Field(ge=0, le=1000)] = None
    nearby: Annotated[float | None, Field(ge=0, le=1000)] = None


class WeightSwitchInput(BaseModel):
    """切换当前生效权重版次；ref 可以是版次 id 或 code。"""

    model_config = ConfigDict(extra="allow")

    version: str | int | None = None
    ref: str | int | None = None
    version_id: int | None = None
    id: int | None = None
    code: str | None = None


class ComparisonInput(BaseModel):
    """发起一次同搜料新旧权重对照；两侧版次均可传 id 或 code。"""

    model_config = ConfigDict(extra="allow")

    requisition_code: Code | None = None
    code: str | None = None
    requisition: str | None = None
    search_code: str | None = None

    baseline_version: str | int | None = None
    old_version: str | int | None = None
    baseline: str | int | None = None
    old: str | int | None = None
    baseline_version_id: int | None = None
    old_version_id: int | None = None

    candidate_version: str | int | None = None
    new_version: str | int | None = None
    candidate: str | int | None = None
    new: str | int | None = None
    candidate_version_id: int | None = None
    new_version_id: int | None = None
