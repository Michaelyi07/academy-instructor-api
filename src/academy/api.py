"""Admin academy instructor API (prefix /api/admin/academy/instructors).

Endpoints: GET list (filters + aggregates), POST create, GET /{id},
PATCH /{id}, POST /{id}/deactivate; plus the association stub endpoint
wired with the deactivation guard for end-to-end 409 testing.

Auth (S2-IAM) is stubbed: a fixed admin principal, documented in README.
"""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from sqlalchemy import String, case, cast, func, select
from sqlalchemy.orm import Session

from .crm import CrmError, get_crm_client
from .guard import InstructorInactive, ensure_instructor_active
from .models import (
    Attachment,
    Course,
    CourseEvaluation,
    CourseInstructor,
    Instructor,
    InstructorStatus,
    InstructorType,
    Base,
    utcnow,
)
from .schemas import ALLOWED_RESPONSE_KEYS, InstructorCreate, InstructorOut, InstructorPatch

app = FastAPI(title="academy-instructor-api")


# ---------------------------------------------------------------- infrastructure

def get_db(request: Request):
    """Yield-style dependency: the session is closed when the request ends,
    so pooled connections never return with an open transaction."""
    db: Session = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def require_admin(request: Request) -> dict:
    """S2-IAM stub: replace with the real identity dependency when available."""
    return {"principal": "admin", "org_id": "org-demo-001", "site_id": "site-001"}


@app.exception_handler(InstructorInactive)
def _inactive_handler(request: Request, exc: InstructorInactive):
    import json as _json
    body = _json.dumps({
        "detail": {
            "error_code": "instructor_inactive",
            "message": "instructor is deactivated and cannot be associated with new courses",
            "instructor_id": str(exc.instructor_id),
        }
    })
    return Response(content=body, status_code=409, media_type="application/json")


def _serialize(instructor: Instructor, course_count: int = 0, avg_score: float | None = None) -> dict:
    out = InstructorOut(
        id=instructor.id,
        org_id=instructor.org_id,
        site_id=instructor.site_id,
        name=instructor.name,
        instructor_type=instructor.instructor_type,
        status=instructor.status,
        contact_id=instructor.contact_id,
        company_id=instructor.company_id,
        title=instructor.title,
        bio=instructor.bio,
        show_company_card=instructor.show_company_card,
        consent_file_id=instructor.consent_file_id,
        created_at=instructor.created_at.isoformat(),
        updated_at=instructor.updated_at.isoformat(),
        course_count=course_count,
        avg_overall_score=avg_score,
    )
    data = out.model_dump(mode="json")
    # belt-and-braces: serialized output may only contain allowlist keys
    extra = set(data.keys()) - ALLOWED_RESPONSE_KEYS
    if extra:
        raise RuntimeError(f"non-allowlist keys leaked into response: {extra}")
    return data


def _aggregates_query(org_id: str, site_id: str):
    """course_count + avg overall score per instructor (via association stub)."""
    assoc = select(
        CourseInstructor.instructor_id.label("iid"),
        func.count(func.distinct(CourseInstructor.course_id)).label("n"),
    ).where(
        CourseInstructor.deleted_at.is_(None),
        CourseInstructor.org_id == org_id,
        CourseInstructor.site_id == site_id,
    ).group_by(CourseInstructor.instructor_id).subquery()

    evals = (
        select(
            CourseInstructor.instructor_id.label("iid"),
            func.avg(CourseEvaluation.overall_score).label("avg_score"),
        )
        .join(CourseEvaluation, CourseEvaluation.course_id == CourseInstructor.course_id)
        .where(
            CourseInstructor.deleted_at.is_(None),
            CourseEvaluation.deleted_at.is_(None),
            CourseInstructor.org_id == org_id,
            CourseInstructor.site_id == site_id,
        )
        .group_by(CourseInstructor.instructor_id)
        .subquery()
    )
    return assoc, evals


def _avg_to_float(v) -> float | None:
    return None if v is None else round(float(v), 2)


# ---------------------------------------------------------------- read endpoints

@app.get("/api/admin/academy/instructors")
def list_instructors(
    instructor_type: Optional[InstructorType] = None,
    status: Optional[InstructorStatus] = None,
    keyword: Optional[str] = None,
    db: Session = Depends(get_db),
    principal: dict = Depends(require_admin),
):
    assoc, evals = _aggregates_query(principal["org_id"], principal["site_id"])
    stmt = (
        select(
            Instructor,
            func.coalesce(assoc.c.n, 0).label("course_count"),
            evals.c.avg_score,
        )
        .outerjoin(assoc, assoc.c.iid == Instructor.id)
        .outerjoin(evals, evals.c.iid == Instructor.id)
        .where(
            Instructor.deleted_at.is_(None),
            Instructor.org_id == principal["org_id"],
            Instructor.site_id == principal["site_id"],
        )
    )
    if instructor_type is not None:
        stmt = stmt.where(Instructor.instructor_type == instructor_type)
    if status is not None:
        stmt = stmt.where(Instructor.status == status)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(Instructor.name.ilike(like))
    rows = db.execute(stmt).all()
    items = []
    for instructor, course_count, avg_score in rows:
        items.append(
            _serialize(instructor, int(course_count), _avg_to_float(avg_score))
        )
    return {"items": items, "total": len(items)}


@app.get("/api/admin/academy/instructors/{instructor_id}")
def get_instructor(
    instructor_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: dict = Depends(require_admin),
):
    assoc, evals = _aggregates_query(principal["org_id"], principal["site_id"])
    row = db.execute(
        select(
            Instructor,
            func.coalesce(assoc.c.n, 0),
            evals.c.avg_score,
        )
        .outerjoin(assoc, assoc.c.iid == Instructor.id)
        .outerjoin(evals, evals.c.iid == Instructor.id)
        .where(
            Instructor.id == instructor_id,
            Instructor.deleted_at.is_(None),
            Instructor.org_id == principal["org_id"],
            Instructor.site_id == principal["site_id"],
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="instructor not found")
    instructor, course_count, avg_score = row
    return _serialize(instructor, int(course_count), _avg_to_float(avg_score))


# ---------------------------------------------------------------- write endpoints

def _check_consent_file(db: Session, consent_file_id: uuid.UUID | None, org_id: str, site_id: str):
    if consent_file_id is not None:
        exists = db.execute(
            select(Attachment.id).where(
                Attachment.id == consent_file_id,
                Attachment.deleted_at.is_(None),
                Attachment.org_id == org_id,
                Attachment.site_id == site_id,
            )
        ).scalar_one_or_none()
        if exists is None:
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "consent_file_not_found",
                    "message": "consent_file_id does not reference an existing attachment",
                },
            )


def _validate_show_company_card(
    db: Session,
    show_company_card: bool,
    consent_file_id: uuid.UUID | None,
    org_id: str,
    site_id: str,
):
    if show_company_card:
        if consent_file_id is None:
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "consent_file_required",
                    "message": "show_company_card=true requires the instructor's consent "
                               "attachment consent_file_id",
                },
            )
        _check_consent_file(db, consent_file_id, org_id, site_id)


@app.post("/api/admin/academy/instructors", status_code=201)
def create_instructor(
    payload: InstructorCreate,
    db: Session = Depends(get_db),
    principal: dict = Depends(require_admin),
):
    org_id, site_id = principal["org_id"], principal["site_id"]
    _validate_show_company_card(db, payload.show_company_card, payload.consent_file_id, org_id, site_id)

    company_id: str | None = None
    contact_name: str | None = None
    if payload.instructor_type == InstructorType.member:
        if not payload.contact_id:
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "contact_id_required",
                    "message": "member instructors require a CRM contact_id",
                },
            )
        try:
            contact = get_crm_client().get_contact(payload.contact_id)
        except CrmError as exc:
            raise HTTPException(
                status_code=422,
                detail={"error_code": "contact_not_found", "message": str(exc)},
            ) from None
        if contact.status in ("departed", "deactivated"):
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "contact_not_eligible",
                    "message": f"CRM contact status is '{contact.status}'; "
                               "departed or deactivated contacts cannot become instructors",
                    "contact_status": contact.status,
                },
            )
        company_id = contact.company_id
        contact_name = contact.name

    instructor = Instructor(
        name=payload.name or contact_name or "",
        instructor_type=payload.instructor_type,
        contact_id=payload.contact_id,
        company_id=company_id,
        title=payload.title,
        bio=payload.bio,
        show_company_card=payload.show_company_card,
        consent_file_id=payload.consent_file_id,
        org_id=org_id,
        site_id=site_id,
        created_by=principal["principal"],
    )
    db.add(instructor)
    db.commit()
    db.refresh(instructor)
    return _serialize(instructor)


@app.patch("/api/admin/academy/instructors/{instructor_id}")
def patch_instructor(
    instructor_id: uuid.UUID,
    payload: InstructorPatch,
    db: Session = Depends(get_db),
    principal: dict = Depends(require_admin),
):
    instructor = db.execute(
        select(Instructor).where(
            Instructor.id == instructor_id,
            Instructor.deleted_at.is_(None),
            Instructor.org_id == principal["org_id"],
            Instructor.site_id == principal["site_id"],
        )
    ).scalar_one_or_none()
    if instructor is None:
        raise HTTPException(status_code=404, detail="instructor not found")

    new_show = payload.show_company_card
    if payload.consent_file_id is not None:
        # a newly supplied consent file must reference an existing attachment
        _check_consent_file(db, payload.consent_file_id, principal["org_id"], principal["site_id"])
    if new_show:
        # turning OFF never needs consent; turning ON requires the consent file
        _validate_show_company_card(db, True, payload.consent_file_id or instructor.consent_file_id,
                                    principal["org_id"], principal["site_id"])

    if payload.name is not None:
        instructor.name = payload.name
    if payload.title is not None:
        instructor.title = payload.title
    if payload.bio is not None:
        instructor.bio = payload.bio
    if payload.consent_file_id is not None:
        instructor.consent_file_id = payload.consent_file_id
    if new_show is not None:
        instructor.show_company_card = new_show
    instructor.updated_at = utcnow()
    db.commit()
    db.refresh(instructor)
    return _serialize(instructor)


@app.post("/api/admin/academy/instructors/{instructor_id}/deactivate")
def deactivate_instructor(
    instructor_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: dict = Depends(require_admin),
):
    instructor = db.execute(
        select(Instructor).where(
            Instructor.id == instructor_id,
            Instructor.deleted_at.is_(None),
            Instructor.org_id == principal["org_id"],
            Instructor.site_id == principal["site_id"],
        )
    ).scalar_one_or_none()
    if instructor is None:
        raise HTTPException(status_code=404, detail="instructor not found")
    instructor.status = InstructorStatus.inactive
    instructor.updated_at = utcnow()
    db.commit()
    db.refresh(instructor)
    # existing course associations are intentionally retained
    return _serialize(instructor)


# ---------------------------------------------------------------- association stub

@app.post("/api/stub/courses/{course_id}/instructors/{instructor_id}", status_code=201)
def associate_instructor(
    course_id: uuid.UUID,
    instructor_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: dict = Depends(require_admin),
):
    """Minimal course-association stub: exists so the deactivation guard is
    testable end-to-end. Real course endpoints call `ensure_instructor_active`
    directly (see guard.py, documented as the integration point in README)."""
    try:
        ensure_instructor_active(instructor_id, db)
    except LookupError:
        raise HTTPException(status_code=404, detail="instructor not found") from None
    course = db.execute(
        select(Course).where(Course.id == course_id, Course.deleted_at.is_(None))
    ).scalar_one_or_none()
    if course is None:
        raise HTTPException(status_code=404, detail="course not found")
    assoc = CourseInstructor(
        course_id=course_id,
        instructor_id=instructor_id,
        org_id=principal["org_id"],
        site_id=principal["site_id"],
        created_by=principal["principal"],
    )
    db.add(assoc)
    db.commit()
    return {"course_id": str(course_id), "instructor_id": str(instructor_id), "status": "associated"}
