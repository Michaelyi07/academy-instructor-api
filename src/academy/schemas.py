"""Response schemas — strict allowlist serialization.

Every instructor response is built ONLY from fields explicitly listed here,
so contact details (mobile/phone/email/wechat...) can never leak into a
response, even if someone adds them to the ORM model later. The privacy
contract is enforced by `instructor_to_dict` walking the serialized output
and asserting no contact-shaped key exists (see tests).
"""
from __future__ import annotations

import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .models import Instructor, InstructorStatus, InstructorType


class InstructorCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=128)
    instructor_type: InstructorType
    contact_id: Optional[str] = None       # required when instructor_type == member
    title: Optional[str] = None
    bio: Optional[str] = None
    show_company_card: bool = False
    consent_file_id: Optional[uuid.UUID] = None


class InstructorPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    title: Optional[str] = None
    bio: Optional[str] = None
    show_company_card: Optional[bool] = None
    consent_file_id: Optional[uuid.UUID] = None


class InstructorOut(BaseModel):
    """Allowlist of exactly the fields a response may contain."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    org_id: str
    site_id: str
    name: str
    instructor_type: InstructorType
    status: InstructorStatus
    contact_id: Optional[str] = None
    company_id: Optional[str] = None
    title: Optional[str] = None
    bio: Optional[str] = None
    show_company_card: bool
    consent_file_id: Optional[uuid.UUID] = None
    created_at: str
    updated_at: str
    # aggregates (list/detail read paths)
    course_count: int = 0
    avg_overall_score: Optional[float] = None


ALLOWED_RESPONSE_KEYS = set(InstructorOut.model_fields.keys())
