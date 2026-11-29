# Academy Instructor Admin API — /api/admin/academy/instructors

Backend instructor management for the academy module: list (with filters +
aggregates), create, read, patch, deactivate; member-instructor creation
resolves the CRM contact and auto-backfills `company_id`; `show_company_card`
is gated by the instructor's consent attachment; deactivated instructors
cannot be attached to new courses (409) while existing associations are
retained; responses never contain contact details (mobile/phone/...).

Stack: FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16. Python 3.11+.

## Run & test

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Linux/macOS: .venv/bin/pip
docker compose up -d db                          # PostgreSQL 16, exposed on port 5433
export DATABASE_URL=postgresql+psycopg2://postgres@<db-host>:5433/instructor_1903
python -m alembic upgrade head
python -m pytest tests -v
```

`DATABASE_URL` (and any credentials) come from environment variables only —
there are no hardcoded hosts; without `DATABASE_URL` the tests skip and the
migration aborts with a clear message.

## Endpoints

| Method | Path | Notes |
|---|---|---|
| GET | `/api/admin/academy/instructors` | filters: `instructor_type`, `status`, `keyword`; each item carries `course_count` and `avg_overall_score` |
| POST | `/api/admin/academy/instructors` | 201; member instructors require `contact_id` (CRM lookup) |
| GET | `/api/admin/academy/instructors/{id}` | includes aggregates |
| PATCH | `/api/admin/academy/instructors/{id}` | partial update; `show_company_card` true->false never needs consent |
| POST | `/api/admin/academy/instructors/{id}/deactivate` | sets status=inactive; existing course associations retained |
| POST | `/api/stub/courses/{course_id}/instructors/{instructor_id}` | association stub -> 409 when instructor inactive |

Error bodies are structured: `{"detail": {"error_code": ..., "message": ...}}`
(`contact_not_eligible` with `contact_status` for 422s, `consent_file_required`,
`consent_file_not_found`, `instructor_inactive` with `instructor_id` for 409s).

## Business rules

1. **Member instructors + CRM**: creation with `instructor_type=member` calls
   the CRM client to resolve `contact_id` -> contact + company; `company_id`
   is auto-backfilled. Contacts with status `departed` or `deactivated` are
   rejected with 422 (`contact_not_eligible`). Unknown contacts -> 422
   (`contact_not_found`).
2. **Consent gate**: `show_company_card=true` requires `consent_file_id`, and
   the API checks the attachment row actually exists (stub table
   `stub_attachment`); missing field -> 422 `consent_file_required`,
   nonexistent file -> 422 `consent_file_not_found`.
3. **Deactivation guard**: deactivated instructors get 409 on new course
   association; existing associations are retained. The guard lives in
   `src/academy/guard.py` (`ensure_instructor_active`) and reads live status
   on every call — re-activated instructors can be associated again.
4. **Privacy allowlist**: responses are serialized through `InstructorOut`,
   a strict allowlist Pydantic schema; contact-shaped keys are structurally
   impossible in output (tests walk every response and additionally poison an
   ORM instance with a `mobile_number` attribute to prove the serializer, not
   the fixture, protects the contract).
5. **Soft delete**: every table carries `deleted_at`; deleted instructors are
   hidden from all endpoints.

## Integration points (other work orders)

- **S2-CRM**: `src/academy/crm.py`. Implement `CrmClient` against the real
  CRM API and return it from `get_crm_client()`; the mock (`MockCrmClient`)
  serves the same interface with fictional contacts. Base URL / credentials
  must come from environment variables.
- **S2-IAM**: `require_admin` in `src/academy/api.py` is a fixed admin stub.
  Replace with the real identity dependency; `org_id` / `site_id` scoping is
  already applied to every query.
- **Course endpoints (other order)**: call
  `ensure_instructor_active(instructor_id, session)` before creating an
  association — that is the entire integration; the stub endpoint above
  exists only so the 409 behavior is testable end-to-end.
- **Attachment service**: the `stub_attachment` table stands in for the real
  attachment store; point the consent existence check at the real service.
