from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.access import allow
from core.db import transaction
from domain import classes

router = APIRouter(prefix="/classes", tags=["Class-wide bag estimation, labels and reconciliation"])


class ClassForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")
    desk_count: int = Field(ge=1, le=40)


class SlipForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    desk_no: int = Field(ge=1, le=40)
    bank_code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,23}$")
    store_code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,23}$")
    depth_left_mm: Decimal = Field(ge=1, le=20, decimal_places=2)
    depth_center_mm: Decimal = Field(ge=1, le=20, decimal_places=2)
    depth_right_mm: Decimal = Field(ge=1, le=20, decimal_places=2)
    early_lesson: bool = False
    far_from_cabinet: bool = False

    @model_validator(mode="after")
    def flags_stay_disjoint(self):
        if self.early_lesson and self.far_from_cabinet:
            raise ValueError("先开课桌与远柜桌是两拨，不能记在同一桌上")
        return self


class WeighingForm(BaseModel):
    desk_no: int = Field(ge=1, le=40)
    actual_g: int = Field(gt=0, le=5000)


@router.post("", status_code=201)
def open_class(form: ClassForm, _user=Depends(allow("operator"))):
    with transaction() as conn:
        return classes.create_class(conn, form.code, form.desk_count)


@router.post("/{code}/slips", status_code=201)
def register(code: str, form: SlipForm, user=Depends(allow("operator"))):
    with transaction() as conn:
        return classes.register_slip(conn, code, form, user["username"])


@router.get("/{code}/slips")
def registered(code: str, _user=Depends(allow())):
    with transaction() as conn:
        return classes.slips(conn, code)


@router.post("/{code}/bag-labels")
def estimate(code: str, _user=Depends(allow("operator"))):
    return classes.estimate_class(code)


@router.get("/{code}/bag-labels")
def posted_labels(code: str, _user=Depends(allow())):
    with transaction() as conn:
        return classes.labels(conn, code)


@router.post("/{code}/weighings", status_code=201)
def reveal(code: str, form: WeighingForm, user=Depends(allow("operator"))):
    with transaction() as conn:
        return classes.record_weighing(conn, code, form.desk_no, form.actual_g, user["username"])


@router.get("/{code}/reconcile")
def settle(code: str, _user=Depends(allow())):
    with transaction() as conn:
        return classes.reconcile(conn, code)
