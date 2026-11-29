"""`kb_parse` style package exports for the academy instructor API."""
from .crm import CrmClient, CrmContact, CrmError, MockCrmClient, get_crm_client, set_crm_client
from .guard import InstructorInactive, ensure_instructor_active

__all__ = [
    "CrmClient",
    "CrmContact",
    "CrmError",
    "MockCrmClient",
    "get_crm_client",
    "set_crm_client",
    "InstructorInactive",
    "ensure_instructor_active",
]
