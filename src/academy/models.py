"""Database models: instructors + attachment stub + course association.

Table conventions follow the platform-wide technical agreement: UUID primary
key, org_id / site_id, created_by, created_at / updated_at / deleted_at
(soft delete).
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    created_by: Mapped[str | None] = mapped_column(String(64), default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class OrgMixin:
    org_id: Mapped[str] = mapped_column(String(64), index=True)
    site_id: Mapped[str] = mapped_column(String(64), index=True)


class InstructorType(str, enum.Enum):
    internal = "internal"
    member = "member"
    external = "external"


class InstructorStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"


class Instructor(Base, TimestampMixin, OrgMixin):
    __tablename__ = "academy_instructor"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(128))
    instructor_type: Mapped[InstructorType] = mapped_column(
        Enum(InstructorType, name="instructor_type")
    )
    status: Mapped[InstructorStatus] = mapped_column(
        Enum(InstructorStatus, name="instructor_status"), default=InstructorStatus.active
    )
    # contact/company identity come from CRM at creation time (member lecturers)
    contact_id: Mapped[str | None] = mapped_column(String(64), index=True)
    company_id: Mapped[str | None] = mapped_column(String(64), index=True)
    title: Mapped[str | None] = mapped_column(String(128))
    bio: Mapped[str | None] = mapped_column(Text)
    show_company_card: Mapped[bool] = mapped_column(default=False)
    consent_file_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), default=None)

    __table_args__ = (Index("ix_instructor_org_site", "org_id", "site_id"),)


class Attachment(Base, TimestampMixin, OrgMixin):
    """Stub for the platform-wide attachment service (S2 dependency).

    Other work orders own the real attachment store; this stub exists so the
    consent check can assert the file row actually exists. The integration
    point is documented in the README.
    """

    __tablename__ = "stub_attachment"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename: Mapped[str] = mapped_column(String(256))


class CourseInstructor(Base, TimestampMixin, OrgMixin):
    """Course <-> instructor association (minimal stub owned by this order).

    Real course CRUD belongs to another work order; this stub exists only so
    the deactivation guard is testable end-to-end (409 on new association).
    """

    __tablename__ = "stub_course_instructor"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    instructor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academy_instructor.id"), index=True
    )


class Course(Base, TimestampMixin, OrgMixin):
    """Minimal course stub: aggregates (course count / avg rating) need rows."""

    __tablename__ = "stub_course"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(128))


class CourseEvaluation(Base, TimestampMixin, OrgMixin):
    """Minimal course evaluation stub for the average overall rating aggregate."""

    __tablename__ = "stub_course_evaluation"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    overall_score: Mapped[float] = mapped_column(Numeric(4, 2))
    score_scale: Mapped[int] = mapped_column(Integer, default=5)
