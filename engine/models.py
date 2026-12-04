from pydantic import BaseModel, Field
from typing import Optional, Literal

class Facts(BaseModel):
    company_name: Optional[str] = None
    what_they_do: Optional[str] = None
    hq_country: Optional[str] = None
    uae_presence: Literal["confirmed", "likely", "none", "unknown"] = "unknown"
    uae_presence_evidence: Optional[str] = None
    employees_global: Optional[int] = None
    employees_uae: Optional[int] = None
    trigger_type: Literal["award", "new_hr_leader", "new_office", "restructuring", "growth", "calendar", "none"] = "none"
    trigger_summary: Optional[str] = None
    trigger_date: Optional[str] = None
    trigger_source_ids: list[str] = Field(default_factory=list)
    program_signal: Literal["initiative", "multi_office_or_onboarding", "none", "unknown"] = "unknown"
    program_signal_evidence: Optional[str] = None
    hr_leader_name: Optional[str] = None
    hr_leader_title: Optional[str] = None
    hr_leader_source_id: Optional[str] = None
    hook: Optional[str] = None
    conflicts: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)

class Draft(BaseModel):
    subject: Optional[str] = None
    body: Optional[str] = None
    angle: Optional[str] = None
    sources_used: list[str] = Field(default_factory=list)
    review_checks: list[str] = Field(default_factory=list)
