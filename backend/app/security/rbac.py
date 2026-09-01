"""Role-based access control: roles, permissions, demo users, dependencies.

Demo auth model (documented honestly in README):
- Demo tokens per role, rotatable via DEMO_TOKENS env (S-4) -> zero setup,
  offline, no committed secrets in production.
- `get_current_user` resolves a bearer token to a User; `require_permission`
  is the dependency factories used by routers to enforce actions.
- This User/dependency contract is what a Parichay SSO / OIDC adapter would
  implement later; nothing outside this module touches tokens.
"""

import hmac
from enum import StrEnum

from fastapi import Depends, Request
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.errors import ForbiddenError, UnauthorizedError


class Role(StrEnum):
    INSPECTOR = "inspector"
    SUPERVISOR = "supervisor"
    AUDITOR = "auditor"
    KB_ADMIN = "kb_admin"
    ADMIN = "admin"


class User(BaseModel):
    username: str
    full_name: str
    role: Role

    @property
    def display(self) -> str:
        return f"{self.full_name} ({self.role.value})"


# Permissions matrix: role -> allowed actions (checked by name in routers).
ROLE_PERMISSIONS: dict[Role, set[str]] = {
    Role.INSPECTOR: {
        "findings.read",
        "findings.update_status",
        "findings.add_note",
        "establishments.read",
        "documents.read",
        "evidence.read",
        "kb.read",
        "risk.read",
        "copilot.use",
        "case.read",
    },
    Role.SUPERVISOR: {
        "findings.read",
        "findings.update_status",
        "findings.add_note",
        "establishments.read",
        "documents.read",
        "evidence.read",
        "kb.read",
        "risk.read",
        "copilot.use",
        "case.read",
        "case.assign",
    },
    Role.AUDITOR: {
        "findings.read",
        "establishments.read",
        "documents.read",
        "evidence.read",
        "kb.read",
        "risk.read",
        "audit.read",
        "case.read",
    },
    Role.KB_ADMIN: {
        "findings.read",
        "establishments.read",
        "documents.read",
        "evidence.read",
        "kb.read",
        "kb.approve",
        "risk.read",
    },
    Role.ADMIN: {
        "admin.read",
        "admin.run_pipeline",
        "admin.seed",
        "audit.read",
        "kb.approve",
        "kb.read",
        "findings.read",
        "findings.update_status",
        "establishments.read",
        "documents.read",
        "evidence.read",
        "risk.read",
        "documents.upload",
        "case.read",
    },
}

def _build_demo_users() -> dict[str, User]:
    """Demo token -> user map built from settings (S-4: tokens are
    env-rotatable; token order maps to inspector..admin)."""
    tokens = get_settings().demo_token_list
    order = [
        (Role.INSPECTOR, "r.mehta", "R. Mehta"),
        (Role.SUPERVISOR, "a.sharma", "A. Sharma"),
        (Role.AUDITOR, "v.iyer", "V. Iyer"),
        (Role.KB_ADMIN, "s.rao", "S. Rao"),
        (Role.ADMIN, "admin", "System Admin"),
    ]
    if len(tokens) != len(order):
        msg = (
            f"DEMO_TOKENS must contain exactly {len(order)} comma-separated "
            f"tokens (inspector, supervisor, auditor, kb_admin, admin); "
            f"got {len(tokens)}."
        )
        raise RuntimeError(msg)
    return {
        token: User(username=username, full_name=full_name, role=role)
        for token, (role, username, full_name) in zip(tokens, order, strict=True)
    }


DEMO_USERS: dict[str, User] = _build_demo_users()


def _eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def get_user_from_token(token: str) -> User | None:
    for candidate, user in DEMO_USERS.items():
        if _eq(token, candidate):
            return user
    return None


def user_can(user: User, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(user.role, set())


def get_current_user(request: Request) -> User:
    auth = request.headers.get("Authorization", "")
    token = auth.removeprefix("Bearer ").strip() if auth else ""
    if not token:
        token = request.headers.get("X-API-Token", "").strip()
    if not token:
        raise UnauthorizedError("Missing API token. Pass 'Authorization: Bearer <demo-token>'.")
    user = get_user_from_token(token)
    if user is None:
        raise UnauthorizedError("Unknown demo token.")
    return user


def require_permission(permission: str):  # noqa: ANN201
    """FastAPI dependency factory enforcing a named permission for the caller."""

    def _dependency(user: User = Depends(get_current_user)) -> User:
        if not user_can(user, permission):
            raise ForbiddenError(
                f"Role '{user.role.value}' lacks permission '{permission}'."
            )
        return user

    return _dependency
