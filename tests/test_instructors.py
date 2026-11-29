"""Acceptance tests for the academy instructor management API.

AC 1: creating a member instructor whose CRM contact has departed returns 422
AC 2: show_company_card=true without consent_file_id returns 422
AC 3: deactivated instructor cannot be associated to a new course (409)
AC 4: no mobile/phone-like contact field appears in any response JSON
"""
from __future__ import annotations

import json
import uuid

import pytest

ORG = "org-demo-001"
SITE = "site-001"

ACTIVE_CONTACT = "ctc-active-001"
DEPARTED_CONTACT = "ctc-departed-002"
DEACTIVATED_CONTACT = "ctc-deactivated-003"


@pytest.fixture(autouse=True)
def _seed_crm(crm_mock):
    crm_mock.add_contact(ACTIVE_CONTACT, "Li Hua", "active", "company-abc")
    crm_mock.add_contact(DEPARTED_CONTACT, "Wang Fang", "departed", "company-abc")
    crm_mock.add_contact(DEACTIVATED_CONTACT, "Zhang Wei", "deactivated", "company-def")


# ------------------------------------------------------------------ helpers

def _walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_keys(item)


def _assert_no_contact_fields(payload):
    forbidden = ("mobile", "phone", "email", "wechat", "contact_info", "telephone")
    keys = [k.lower() for k in _walk_keys(payload)]
    leaks = [k for k in keys if any(f in k for f in forbidden)]
    assert not leaks, f"contact fields leaked into response: {leaks}"


def _create(client, **overrides):
    body = {
        "name": "Prof. Chen",
        "instructor_type": "external",
        "title": "Senior Lecturer",
    }
    body.update(overrides)
    return client.post("/api/admin/academy/instructors", json=body)


# ------------------------------------------------------------------ AC 1

def test_member_instructor_created_from_active_contact(client):
    r = client.post("/api/admin/academy/instructors", json={
        "name": "Li Hua", "instructor_type": "member", "contact_id": ACTIVE_CONTACT,
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["company_id"] == "company-abc"      # auto-backfilled from CRM
    assert body["contact_id"] == ACTIVE_CONTACT
    _assert_no_contact_fields(body)


def test_departed_contact_rejected_with_422(client):
    r = client.post("/api/admin/academy/instructors", json={
        "name": "Wang Fang", "instructor_type": "member", "contact_id": DEPARTED_CONTACT,
    })
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["error_code"] == "contact_not_eligible"
    assert detail["contact_status"] == "departed"


def test_deactivated_contact_rejected_with_422(client):
    r = client.post("/api/admin/academy/instructors", json={
        "name": "Zhang Wei", "instructor_type": "member", "contact_id": DEACTIVATED_CONTACT,
    })
    assert r.status_code == 422
    assert r.json()["detail"]["contact_status"] == "deactivated"


def test_unknown_contact_rejected_with_422(client):
    r = client.post("/api/admin/academy/instructors", json={
        "name": "Nobody", "instructor_type": "member", "contact_id": "ctc-unknown-999",
    })
    assert r.status_code == 422
    assert r.json()["detail"]["error_code"] == "contact_not_found"


# ------------------------------------------------------------------ AC 2

def test_show_company_card_without_consent_file_422(client):
    r = _create(client, show_company_card=True)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["error_code"] == "consent_file_required"


def test_show_company_card_with_nonexistent_consent_file_422(client):
    r = _create(client, show_company_card=True, consent_file_id=str(uuid.uuid4()))
    assert r.status_code == 422
    assert r.json()["detail"]["error_code"] == "consent_file_not_found"


def test_show_company_card_with_existing_consent_file_201(client, consent_attachment):
    r = _create(client, show_company_card=True, consent_file_id=str(consent_attachment))
    assert r.status_code == 201, r.text
    assert r.json()["show_company_card"] is True
    assert r.json()["consent_file_id"] == str(consent_attachment)


def test_patch_company_card_off_needs_no_consent(client, consent_attachment):
    r = _create(client, show_company_card=True, consent_file_id=str(consent_attachment))
    assert r.status_code == 201
    r2 = client.patch(f"/api/admin/academy/instructors/{r.json()['id']}",
                      json={"show_company_card": False})
    assert r2.status_code == 200, r2.text
    assert r2.json()["show_company_card"] is False


def test_patch_company_card_on_still_requires_consent(client):
    r = _create(client)
    assert r.status_code == 201
    r2 = client.patch(f"/api/admin/academy/instructors/{r.json()['id']}",
                      json={"show_company_card": True})
    assert r2.status_code == 422


# ------------------------------------------------------------------ AC 3

def test_associate_active_instructor_201(client, session_factory, seed_courses):
    from academy.models import Course
    cid = uuid.uuid4()
    with session_factory() as s:
        s.add(Course(id=cid, name="intro-101", org_id=ORG, site_id=SITE))
        s.commit()
    r = _create(client)
    iid = r.json()["id"]
    r2 = client.post(f"/api/stub/courses/{cid}/instructors/{iid}")
    assert r2.status_code == 201, r2.text


def test_deactivated_instructor_association_409(client, session_factory):
    from academy.models import Course
    cid = uuid.uuid4()
    with session_factory() as s:
        s.add(Course(id=cid, name="intro-102", org_id=ORG, site_id=SITE))
        s.commit()
    r = _create(client)
    iid = r.json()["id"]
    d = client.post(f"/api/admin/academy/instructors/{iid}/deactivate")
    assert d.status_code == 200
    assert d.json()["status"] == "inactive"

    r2 = client.post(f"/api/stub/courses/{cid}/instructors/{iid}")
    assert r2.status_code == 409, r2.text
    body = r2.json()["detail"]
    assert body["error_code"] == "instructor_inactive"
    assert body["instructor_id"] == iid

    # existing associations are retained: list/detail still work
    g = client.get(f"/api/admin/academy/instructors/{iid}")
    assert g.status_code == 200
    assert g.json()["status"] == "inactive"


def test_reactivated_instructor_can_associate_again(client, session_factory, seed_courses):
    from academy.models import Course, Instructor, InstructorStatus
    cid = uuid.uuid4()
    with session_factory() as s:
        s.add(Course(id=cid, name="intro-103", org_id=ORG, site_id=SITE))
        s.commit()
    r = _create(client)
    iid = uuid.UUID(r.json()["id"])
    assert client.post(f"/api/admin/academy/instructors/{iid}/deactivate").status_code == 200
    assert client.post(f"/api/stub/courses/{cid}/instructors/{iid}").status_code == 409
    # re-activate directly in DB (no activate endpoint in this order's scope)
    with session_factory() as s:
        inst = s.get(Instructor, iid)
        inst.status = InstructorStatus.active
        s.commit()
    assert client.post(f"/api/stub/courses/{cid}/instructors/{iid}").status_code == 201


# ------------------------------------------------------------------ AC 4

def _poisoned_instructor(session_factory, instructor_id):
    """Set a contact-shaped attribute at runtime; the serializer must still
    filter it out (privacy contract lives in the serializer, not fixtures)."""
    from academy.models import Instructor
    with session_factory() as s:
        inst = s.get(Instructor, uuid.UUID(instructor_id))
        inst.mobile_number = "13800000000"  # deliberately poisoned attribute
        s.commit()


def test_no_mobile_field_in_any_response(client, session_factory, seed_courses, consent_attachment):
    r = _create(client, show_company_card=True, consent_file_id=str(consent_attachment))
    assert r.status_code == 201
    iid = r.json()["id"]

    _poisoned_instructor(session_factory, iid)
    cid = uuid.uuid4()
    from academy.models import Course
    with session_factory() as s:
        s.add(Course(id=cid, name="priv-101", org_id=ORG, site_id=SITE))
        s.commit()
    seed_courses(iid, 1, {0: [4.5]})
    client.post(f"/api/admin/academy/instructors/{iid}/deactivate")

    responses = [
        client.get("/api/admin/academy/instructors"),
        client.get("/api/admin/academy/instructors?keyword=Chen"),
        client.get("/api/admin/academy/instructors?instructor_type=external"),
        client.get("/api/admin/academy/instructors?status=inactive"),
        client.get(f"/api/admin/academy/instructors/{iid}"),
        client.patch(f"/api/admin/academy/instructors/{iid}", json={"title": "T2"}),
        _create(client, name="Second Lecturer"),
        client.post(f"/api/admin/academy/instructors/{iid}/deactivate"),
    ]
    for resp in responses:
        assert resp.status_code in (200, 201), resp.text
        _assert_no_contact_fields(resp.json())


# ------------------------------------------------------------------ aggregates

def test_list_returns_course_count_and_avg_score(client, seed_courses, session_factory):
    r = _create(client)
    iid = r.json()["id"]
    seed_courses(uuid.UUID(iid), 2, {0: [4.0, 5.0], 1: [3.0]})
    lst = client.get("/api/admin/academy/instructors")
    item = next(x for x in lst.json()["items"] if x["id"] == iid)
    assert item["course_count"] == 2
    assert item["avg_overall_score"] == 4.0  # (4+5+3)/3

    det = client.get(f"/api/admin/academy/instructors/{iid}")
    assert det.json()["course_count"] == 2
    assert det.json()["avg_overall_score"] == 4.0


def test_filters_work(client, seed_courses):
    r1 = _create(client, name="Alpha", instructor_type="external")
    r2 = client.post("/api/admin/academy/instructors", json={
        "name": "Beta", "instructor_type": "member", "contact_id": ACTIVE_CONTACT})
    iid2 = r2.json()["id"]
    seed_courses(uuid.UUID(iid2), 1, {0: [4.0]})
    client.post(f"/api/admin/academy/instructors/{iid2}/deactivate")

    by_type = client.get("/api/admin/academy/instructors?instructor_type=member")
    assert [x["name"] for x in by_type.json()["items"]] == ["Beta"]
    by_status = client.get("/api/admin/academy/instructors?status=active")
    assert [x["name"] for x in by_status.json()["items"]] == ["Alpha"]
    by_kw = client.get("/api/admin/academy/instructors?keyword=alp")
    assert [x["name"] for x in by_kw.json()["items"]] == ["Alpha"]


def test_soft_deleted_instructor_hidden(client, session_factory):
    r = _create(client)
    iid = uuid.UUID(r.json()["id"])
    from academy.models import Instructor
    from datetime import datetime, timezone
    with session_factory() as s:
        s.get(Instructor, iid).deleted_at = datetime.now(timezone.utc)
        s.commit()
    assert client.get(f"/api/admin/academy/instructors/{iid}").status_code == 404


def test_internal_instructor_needs_no_crm(client):
    r = _create(client, instructor_type="internal", name="Internal Staff")
    assert r.status_code == 201
    assert r.json()["company_id"] is None
