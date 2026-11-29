"""Test fixtures: real PostgreSQL 16, schema via alembic migrations (no create_all)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from academy.db import make_engine, make_session_factory
from academy.crm import MockCrmClient, set_crm_client

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    pytest.skip("DATABASE_URL environment variable is required (PostgreSQL 16)", allow_module_level=True)

ORG = "org-demo-001"
SITE = "site-001"


def _run_alembic_upgrade() -> None:
    """Apply migrations with the real alembic runner (SOP: no create_all)."""
    env = dict(os.environ, DATABASE_URL=DATABASE_URL)
    r = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(ROOT), env=env, capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"alembic upgrade failed:\n{r.stdout}\n{r.stderr}")


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    engine = make_engine(DATABASE_URL)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    _run_alembic_upgrade()
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_tables(migrated_db):
    engine = make_engine(DATABASE_URL)
    with engine.begin() as conn:
        for t in ("stub_course_instructor", "stub_course_evaluation", "stub_course",
                  "stub_attachment", "academy_instructor"):
            conn.execute(text(f"TRUNCATE TABLE {t} CASCADE"))
    yield


@pytest.fixture()
def session_factory():
    return make_session_factory(DATABASE_URL)


@pytest.fixture()
def client(session_factory):
    from fastapi.testclient import TestClient
    from academy.api import app, require_admin

    app.state.session_factory = session_factory

    def _admin():
        return {"principal": "admin", "org_id": ORG, "site_id": SITE}

    app.dependency_overrides[require_admin] = _admin
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def crm_mock():
    mock = MockCrmClient()
    set_crm_client(mock)
    yield mock
    set_crm_client(None)
    # restore default lazily-created mock on next call
    import academy.crm as crm_mod
    crm_mod._client = None


@pytest.fixture()
def consent_attachment(session_factory):
    import uuid
    from academy.models import Attachment

    att_id = uuid.uuid4()
    with session_factory() as s:
        s.add(Attachment(
            id=att_id, filename="consent-letter.pdf", org_id=ORG, site_id=SITE
        ))
        s.commit()
    return att_id


@pytest.fixture()
def seed_courses(session_factory):
    """Create courses, evaluations and associations for aggregate testing."""
    import uuid
    from academy.models import Course, CourseEvaluation, CourseInstructor, Instructor

    def _seed(instructor_id, n_courses, scores):
        ids = []
        with session_factory() as s:
            for i in range(n_courses):
                cid = uuid.uuid4()
                s.add(Course(id=cid, name=f"course-{i}", org_id=ORG, site_id=SITE))
                s.add(CourseInstructor(
                    course_id=cid, instructor_id=instructor_id, org_id=ORG, site_id=SITE
                ))
                for score in scores.get(i, []):
                    s.add(CourseEvaluation(
                        course_id=cid, overall_score=score, org_id=ORG, site_id=SITE
                    ))
                ids.append(cid)
            s.commit()
        return ids

    return _seed
