"""Validated contracts for Shield analysis and Resolve case management."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from rakshak_verify.domain.services.complaint_classifier import ComplaintCategory
from rakshak_verify.domain.value_objects.risk_signal import RiskLevel


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ShieldInput(StrictInput):
    input_type: Literal["sms", "qr_context", "beneficiary", "amount"]
    text: str = Field(default="", max_length=8000)
    amount_paise: int | None = Field(default=None, strict=True, gt=0, le=2_147_483_647)
    data_mode: Literal["actual", "mock"] = "actual"
    consent: Literal[True]

    @model_validator(mode="after")
    def require_input(self) -> "ShieldInput":
        if self.input_type == "amount" and self.amount_paise is None:
            raise ValueError("An amount is required")
        if self.input_type != "amount" and not self.text:
            raise ValueError("Text is required")
        return self


class ShieldOutput(BaseModel):
    analysis_id: str
    input_type: str
    input_text: str
    risk_level: RiskLevel
    explanation: str
    indicators: list[dict[str, Any]]
    details: dict[str, Any]
    rule_version: str
    is_simulated: bool
    advisory_only: Literal[True] = True
    created_at: datetime


class ShieldList(BaseModel):
    items: list[ShieldOutput]
    limit: int
    offset: int


class ComplaintInput(StrictInput):
    complaint_text: str = Field(min_length=5, max_length=8000)
    transaction_reference: str | None = Field(default=None, max_length=255)
    customer_reference: str = Field(default="", max_length=128)
    data_mode: Literal["actual", "mock"] = "actual"
    consent: Literal[True]


class PolicyOutput(BaseModel):
    policy_id: str = "manual_grievance_review"
    policy_version: str = "1"
    result: Literal["MANUAL_REVIEW"] = "MANUAL_REVIEW"
    explanation: str
    verification_id: str | None = None
    verification_state: str | None = None
    amount_paise: int | None = None
    tat_deadline: datetime | None = None
    compensation_eligible: bool | None = None
    source_reference: str | None = None


class DisputeOutput(BaseModel):
    case_id: str
    complaint_text: str
    customer_reference: str
    category: ComplaintCategory
    verification_id: str | None
    verification_state: str | None
    state: str
    is_simulated: bool
    version: int
    created_by: str
    proposal: str | None
    proposed_by: str | None
    resolution: str | None
    available_actions: list[str]
    policy: PolicyOutput
    created_at: datetime
    updated_at: datetime


class DisputeList(BaseModel):
    items: list[DisputeOutput]
    limit: int
    offset: int


class CaseAction(StrictInput):
    action: Literal[
        "add_information",
        "request_information",
        "escalate",
        "propose",
        "approve",
        "reject",
        "resolve",
        "close",
    ]
    reason: str = Field(min_length=5, max_length=2000)
    expected_version: int = Field(ge=0)


class HistoryItem(BaseModel):
    id: str
    action: str
    actor: str | None
    old_state: str | None
    new_state: str | None
    details: str | None
    created_at: datetime


class HistoryOutput(BaseModel):
    items: list[HistoryItem]
    limit: int
    offset: int


class SmsInput(StrictInput):
    sms_text: str = Field(min_length=1, max_length=8000)
    data_mode: Literal["actual", "mock"] = "actual"
    consent: Literal[True]


class QrInput(StrictInput):
    qr_data: str = Field(min_length=1, max_length=8000)
    data_mode: Literal["actual", "mock"] = "actual"
    consent: Literal[True]
