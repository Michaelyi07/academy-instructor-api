"""Deactivation guard — the single integration point for course-side endpoints.

`ensure_instructor_active(instructor_id, session)` raises `InstructorInactive`
(HTTP 409 at the API layer) when the instructor is not active. Real course
endpoints (other work orders) call this helper before creating an
association; the minimal stub endpoint in api.py wires the same guard so the
409 behavior is testable end-to-end.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Instructor, InstructorStatus


class InstructorInactive(Exception):
    def __init__(self, instructor_id: uuid.UUID):
        self.instructor_id = instructor_id
        super().__init__(f"instructor {instructor_id} is not active")


def ensure_instructor_active(instructor_id: uuid.UUID, session: Session) -> Instructor:
    """Return the live instructor row or raise InstructorInactive (=> 409).

    Reads the current status from the database every call - re-activating an
    instructor immediately re-allows associations.
    """
    instructor = session.execute(
        select(Instructor).where(
            Instructor.id == instructor_id, Instructor.deleted_at.is_(None)
        )
    ).scalar_one_or_none()
    if instructor is None:
        raise LookupError(f"instructor {instructor_id} not found")
    if instructor.status != InstructorStatus.active:
        raise InstructorInactive(instructor_id)
    return instructor
