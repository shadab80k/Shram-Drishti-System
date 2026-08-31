"""User and Role persistence (demo users also mirrored in security.rbac).

Stored here so audit/permission changes could later be administered
dynamically; the demo token map remains the auth source for offline use.
"""

from __future__ import annotations

from sqlalchemy import JSON, Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.common import TimestampMixin, UUIDMixin


class RoleModel(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "role"

    name: Mapped[str] = mapped_column(String(30), unique=True)
    description: Mapped[str] = mapped_column(String(200), default="")
    permissions_json: Mapped[list] = mapped_column(JSON, default=list)

    users: Mapped[list[UserModel]] = relationship(back_populates="role")


class UserModel(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "user"

    username: Mapped[str] = mapped_column(String(100), unique=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    role_id: Mapped[str | None] = mapped_column(
        ForeignKey("role.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    role = relationship("RoleModel", back_populates="users")
