# Verification — academy instructor management API

Environment: Windows Server (win32), Python 3.13.14 (fresh venv), FastAPI
0.165.0, SQLAlchemy 2.0.58, Alembic 1.20.1, pydantic 2.14.4, pytest 9.2.0,
PostgreSQL 16.9 (compiled by Visual C++ build 1943, 64-bit) as a local
instance on port 5433.
Schema applied with `alembic upgrade head` (no create_all shortcut).

## Acceptance criteria mapping

| # | Acceptance criterion | Evidence |
|---|---|---|
| 1 | Member lecturer contact_id creates and returns 422 when the corresponding contact has left the job | `test_departed_contact_rejected_with_422` (422 + `contact_status: "departed"`), `test_deactivated_contact_rejected_with_422`, `test_unknown_contact_rejected_with_422`; creation from an active contact auto-backfills `company_id` (`test_member_instructor_created_from_active_contact`) |
| 2 | Setting show_company_card=true when consent_file_id is not provided returns 422 | `test_show_company_card_without_consent_file_422` (`consent_file_required`), `test_show_company_card_with_nonexistent_consent_file_422` (existence check), `test_show_company_card_with_existing_consent_file_201`, `test_patch_company_card_off_needs_no_consent`, `test_patch_company_card_on_still_requires_consent` |
| 3 | Deactivate the instructor and then link back to the new course returns 409 | `test_deactivated_instructor_association_409` (409 + `instructor_id` in body, existing data readable afterwards), `test_reactivated_instructor_can_associate_again` (guard reads live status), `test_associate_active_instructor_201` |
| 4 | Mobile-related fields do not appear in the interface response JSON | `test_no_mobile_field_in_any_response` walks list / filtered lists / detail / patch / create / deactivate responses asserting no key contains mobile/phone/email/wechat/contact_info, plus a poisoned ORM instance (`mobile_number` set at runtime) proving the allowlist serializer filters it |

## Real run (command + raw output)

```
$ DATABASE_URL=postgresql+psycopg2://postgres@<db-host>:5433/instructor_1903 python -m pytest tests -v
============================= test session starts =============================
platform win32 -- Python 3.13.14, pytest-9.2.0
configfile: pytest.ini
collected 17 items

tests/test_instructors.py::test_member_instructor_created_from_active_contact PASSED [  5%]
tests/test_instructors.py::test_departed_contact_rejected_with_422 PASSED [ 11%]
tests/test_instructors.py::test_deactivated_contact_rejected_with_422 PASSED [ 17%]
tests/test_instructors.py::test_unknown_contact_rejected_with_422 PASSED [ 23%]
tests/test_instructors.py::test_show_company_card_without_consent_file_422 PASSED [ 29%]
tests/test_instructors.py::test_show_company_card_with_nonexistent_consent_file_422 PASSED [ 35%]
tests/test_instructors.py::test_show_company_card_with_existing_consent_file_201 PASSED [ 41%]
tests/test_instructors.py::test_patch_company_card_off_needs_no_consent PASSED [ 47%]
tests/test_instructors.py::test_patch_company_card_on_still_requires_consent PASSED [ 52%]
tests/test_instructors.py::test_associate_active_instructor_201 PASSED   [ 58%]
tests/test_instructors.py::test_deactivated_instructor_association_409 PASSED [ 64%]
tests/test_instructors.py::test_reactivated_instructor_can_associate_again PASSED [ 70%]
tests/test_instructors.py::test_no_mobile_field_in_any_response PASSED   [ 76%]
tests/test_instructors.py::test_list_returns_course_count_and_avg_score PASSED [ 82%]
tests/test_instructors.py::test_filters_work PASSED                      [ 88%]
tests/test_instructors.py::test_soft_deleted_instructor_hidden PASSED    [ 94%]
tests/test_instructors.py::test_internal_instructor_needs_no_crm PASSED  [100%]

======================= 17 passed, 1 warning in 14.01s ========================
```

(the single warning is starlette's TestClient httpx deprecation notice, unrelated to behavior)

## Migration on an empty database

```
$ python -m alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume non-transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_create_tables
```

The tests themselves run the alembic runner against the live PostgreSQL 16.9
instance (`tests/conftest.py::_run_alembic_upgrade`); tables come from the
migration, never from `Base.metadata.create_all`.
