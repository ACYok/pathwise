import re
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, func, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^1[3-9]\d{9}$")


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="student", server_default="student")  # student / admin
    nickname: Mapped[str | None] = mapped_column(String(50), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


def ensure_user_schema(engine: Engine) -> None:
    """Add contact-login columns for databases created before this feature."""
    inspector = inspect(engine)
    if "user" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("user")}

    def add_column(column_name: str, ddl: str) -> None:
        if column_name in columns:
            return
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE user ADD COLUMN {column_name} {ddl}"))

    add_column("email", "VARCHAR(255) NULL")
    add_column("phone", "VARCHAR(20) NULL")
    add_column("role", "VARCHAR(20) NOT NULL DEFAULT 'student'")

    with engine.begin() as conn:
        rows = conn.execute(text("SELECT id, username, email, phone FROM user")).mappings().all()
        seen_emails = {row["email"] for row in rows if row["email"]}
        seen_phones = {row["phone"] for row in rows if row["phone"]}
        for row in rows:
            username = (row["username"] or "").strip()
            if not row["email"] and EMAIL_RE.match(username):
                email = username.lower()
                if email not in seen_emails:
                    conn.execute(text("UPDATE user SET email = :email WHERE id = :id"), {"email": email, "id": row["id"]})
                    seen_emails.add(email)
            if not row["phone"] and PHONE_RE.match(username) and username not in seen_phones:
                conn.execute(text("UPDATE user SET phone = :phone WHERE id = :id"), {"phone": username, "id": row["id"]})
                seen_phones.add(username)

    refreshed = inspect(engine)
    index_names = {index["name"] for index in refreshed.get_indexes("user")}
    with engine.begin() as conn:
        if "ix_user_email" not in index_names:
            conn.execute(text("CREATE UNIQUE INDEX ix_user_email ON user (email)"))
        if "ix_user_phone" not in index_names:
            conn.execute(text("CREATE UNIQUE INDEX ix_user_phone ON user (phone)"))
