"""create instructor + stub tables

Revision ID: 0001_create_tables
Revises:
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_create_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE TYPE instructor_type AS ENUM ('internal', 'member', 'external')")
    op.execute("CREATE TYPE instructor_status AS ENUM ('active', 'inactive')")

    op.create_table(
        "academy_instructor",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.String(64), nullable=False, index=True),
        sa.Column("site_id", sa.String(64), nullable=False, index=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("instructor_type", postgresql.ENUM("internal", "member", "external",
                                             name="instructor_type", create_type=False), nullable=False),
        sa.Column("status", postgresql.ENUM("active", "inactive",
                                    name="instructor_status", create_type=False), nullable=False),
        sa.Column("contact_id", sa.String(64), nullable=True, index=True),
        sa.Column("company_id", sa.String(64), nullable=True, index=True),
        sa.Column("title", sa.String(128), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column("show_company_card", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("consent_file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_instructor_org_site", "academy_instructor", ["org_id", "site_id"])

    op.create_table(
        "stub_attachment",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.String(64), nullable=False, index=True),
        sa.Column("site_id", sa.String(64), nullable=False, index=True),
        sa.Column("filename", sa.String(256), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "stub_course",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.String(64), nullable=False, index=True),
        sa.Column("site_id", sa.String(64), nullable=False, index=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "stub_course_evaluation",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.String(64), nullable=False, index=True),
        sa.Column("site_id", sa.String(64), nullable=False, index=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("overall_score", sa.Numeric(4, 2), nullable=False),
        sa.Column("score_scale", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "stub_course_instructor",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.String(64), nullable=False, index=True),
        sa.Column("site_id", sa.String(64), nullable=False, index=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column(
            "instructor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("academy_instructor.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("stub_course_instructor")
    op.drop_table("stub_course_evaluation")
    op.drop_table("stub_course")
    op.drop_table("stub_attachment")
    op.drop_index("ix_instructor_org_site", table_name="academy_instructor")
    op.drop_table("academy_instructor")
    op.execute("DROP TYPE IF EXISTS instructor_status")
    op.execute("DROP TYPE IF EXISTS instructor_type")
