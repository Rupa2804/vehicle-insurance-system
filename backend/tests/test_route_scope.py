"""Guards that new routes cannot slip past authorization.

The app's OpenAPI schema lists every route. For each one we check that:
* every ID in the path has a record-scope rule in permissions.py, so a
  customer or surveyor cannot reach someone else's record by changing an ID;
* every route in EXPLICIT_OPERATIONS exists (catches typos), and every route
  added by the upgrade is listed there with exact roles.
"""

import re

import app.main as main
from app.auth.permissions import EXPLICIT_OPERATIONS, _operation_allowed

# Path parameters that _ensure_record_scope checks.
SCOPED_PARAMS = {
    "customer_id", "vehicle_id", "policy_id", "accident_id", "claim_id",
    "inspection_id", "assessment_id", "settlement_id", "payment_id",
    "notification_id", "evidence_id", "request_id", "finding_id", "session_id",
}
# Path parameters only reachable by staff roles that see every record.
STAFF_ONLY_PARAMS = {"surveyor_id", "user_id"}

# Route prefixes introduced by the digital claims upgrade.
UPGRADE_PATTERNS = (
    "/notifications",
    "/claims/{claim_id}/timeline",
    "/claims/{claim_id}/evidence",
    "/evidence-requests",
    "/claims/{claim_id}/self-inspection",
    "/claims/{claim_id}/remote-inspection-requests",
    "/inspections/{inspection_id}/checklist",
    "/inspections/{inspection_id}/submit",
    "/inspections/{inspection_id}/assign",
    "/inspections/{inspection_id}/findings",
    "/inspections/{inspection_id}/report",
    "/inspections/{inspection_id}/video-sessions",
    "/video-sessions",
)

ROLES = ("CUSTOMER", "AGENT", "CLAIMS_OFFICER", "SURVEYOR", "FINANCE", "MANAGER")


def _operations() -> list[tuple[str, str]]:
    schema = main.app.openapi()
    return [
        (method.upper(), path)
        for path, methods in schema["paths"].items()
        for method in methods
    ]


def test_every_id_parameter_has_a_scope_rule() -> None:
    unknown = []
    for method, path in _operations():
        for param in re.findall(r"{(\w+)}", path):
            if param in SCOPED_PARAMS:
                continue
            if param in STAFF_ONLY_PARAMS and not any(
                _operation_allowed(role, method, path) for role in ("CUSTOMER", "SURVEYOR")
            ):
                continue
            unknown.append(f"{method} {path} ({param})")
    assert unknown == []


def test_explicit_operations_match_real_routes() -> None:
    real = {f"{method} {path}" for method, path in _operations()}
    assert sorted(set(EXPLICIT_OPERATIONS) - real) == []


def test_upgrade_routes_have_explicit_roles() -> None:
    missing = [
        f"{method} {path}"
        for method, path in _operations()
        if path.startswith(UPGRADE_PATTERNS)
        and f"{method} {path}" not in EXPLICIT_OPERATIONS
    ]
    assert missing == []


def test_role_matrix_for_evidence() -> None:
    def allowed(operation: str) -> set[str]:
        method, path = operation.split(" ", 1)
        return {role for role in ROLES if _operation_allowed(role, method, path)}

    assert allowed("POST /claims/{claim_id}/evidence/upload-url") == {"CUSTOMER", "AGENT", "SURVEYOR"}
    assert "FINANCE" not in allowed("GET /claims/{claim_id}/evidence")
    assert allowed("POST /claims/{claim_id}/evidence-requests") == {"CLAIMS_OFFICER", "SURVEYOR"}
    assert allowed("POST /evidence-requests/{request_id}/fulfil") == {"CUSTOMER"}
    # Surveyors never gain claim decision authority.
    assert "SURVEYOR" not in allowed("PATCH /claims/{claim_id}/status")
