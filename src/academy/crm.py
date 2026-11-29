"""CRM client with mock implementation (integration point for S2-CRM).

The real CRM service belongs to work order S2-CRM. Until it ships, the mock
below resolves contact_id -> contact + company from an in-memory fixture.

Integration point: implement `CrmClient` against the real CRM API and swap
`get_crm_client()` to return it; base URL and credentials come from
environment variables only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol


class CrmError(Exception):
    pass


@dataclass
class CrmContact:
    contact_id: str
    name: str
    status: str  # "active" | "deactivated" | "departed"
    company_id: str | None


class CrmClient(Protocol):
    def get_contact(self, contact_id: str) -> CrmContact: ...


class MockCrmClient:
    """In-memory CRM stub with fictional contacts (no real data)."""

    def __init__(self) -> None:
        self._contacts: dict[str, CrmContact] = {}

    def add_contact(
        self, contact_id: str, name: str, status: str, company_id: str | None
    ) -> CrmContact:
        c = CrmContact(contact_id=contact_id, name=name, status=status, company_id=company_id)
        self._contacts[contact_id] = c
        return c

    def get_contact(self, contact_id: str) -> CrmContact:
        c = self._contacts.get(contact_id)
        if c is None:
            raise CrmError(f"contact '{contact_id}' not found in CRM")
        return c


_client: CrmClient | None = None


def get_crm_client() -> CrmClient:
    """Swap point: return the real CRM client once S2-CRM is available."""
    global _client
    if _client is None:
        # real client would read CRM_BASE_URL / CRM_API_KEY from env vars here
        os.environ.setdefault("CRM_MODE", "mock")
        _client = MockCrmClient()
    return _client


def set_crm_client(client: CrmClient | None) -> None:
    global _client
    _client = client
