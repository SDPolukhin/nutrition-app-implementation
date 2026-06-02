"""Entry point for ``python -m app.admin``.

Subcommands implement the operator surface that has no HTTP equivalent:

* ``promote <email>``       — set ``users.is_instance_admin = true``
* ``demote  <email>``       — clear the flag (refuses to leave zero admins)
* ``create-admin <email>``  — provision a new user + personal family and
                              promote them in one transaction. Prompts
                              for the password on stdin.
* ``list-admins``           — print every user with the flag set.

Connects to the database using ``DATABASE_ADMIN_URL`` when configured,
falling back to ``DATABASE_URL`` — same precedence as Alembic's env.py
(operator surface bypasses RLS just like migrations do).
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.components.user.models import User
from app.components.user.service import UserService
from app.config import get_settings
from app.shared.passwords import validate_password


def _resolve_url() -> str:
    settings = get_settings()
    return (
        settings.database_admin_url
        or os.environ.get("DATABASE_ADMIN_URL")
        or settings.database_url
    )


@contextmanager
def _session() -> Iterator[Session]:
    engine = create_engine(_resolve_url(), future=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
        engine.dispose()


def _require_user(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        raise SystemExit(f"error: no user with email {email!r}")
    return user


def _count_instance_admins(db: Session) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.is_instance_admin.is_(True))
        )
        or 0
    )


def cmd_promote(args: argparse.Namespace) -> None:
    with _session() as db:
        user = _require_user(db, args.email)
        if user.is_instance_admin:
            print(f"{user.email} is already an instance admin; nothing to do.")
            return
        user.is_instance_admin = True
        db.flush()
        print(f"Promoted {user.email} to instance admin.")


def cmd_demote(args: argparse.Namespace) -> None:
    with _session() as db:
        user = _require_user(db, args.email)
        if not user.is_instance_admin:
            print(f"{user.email} is not an instance admin; nothing to do.")
            return
        if _count_instance_admins(db) <= 1:
            raise SystemExit(
                "error: refusing to demote the last instance admin "
                "(would leave the deployment with no operator)."
            )
        user.is_instance_admin = False
        db.flush()
        print(f"Demoted {user.email}; instance-admin flag cleared.")


def _prompt_password() -> str:
    """Read a password twice from stdin without echo, confirming the
    repeat matches. Validates against the same policy the HTTP path uses.
    """
    pw = getpass.getpass("Password: ")
    confirm = getpass.getpass("Confirm:  ")
    if pw != confirm:
        raise SystemExit("error: passwords do not match")
    validate_password(pw)
    return pw


def cmd_create_admin(args: argparse.Namespace) -> None:
    name = args.name or args.email.split("@", 1)[0]
    password = _prompt_password()
    service = UserService()
    with _session() as db:
        user, _family = service.bootstrap_user(
            db,
            email=args.email,
            password=password,
            name=name,
            is_instance_admin=True,
        )
        db.flush()
        print(f"Created instance admin {user.email} ({user.id}).")


def cmd_list_admins(_args: argparse.Namespace) -> None:
    with _session() as db:
        rows = db.scalars(
            select(User).where(User.is_instance_admin.is_(True)).order_by(User.email)
        ).all()
        if not rows:
            print("(no instance admins)")
            return
        for user in rows:
            print(f"{user.email}\t{user.id}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.admin",
        description="Operator CLI for nutrition-tracker instance administration.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_promote = sub.add_parser("promote", help="Grant instance-admin to an existing user.")
    p_promote.add_argument("email")
    p_promote.set_defaults(func=cmd_promote)

    p_demote = sub.add_parser("demote", help="Revoke instance-admin from an existing user.")
    p_demote.add_argument("email")
    p_demote.set_defaults(func=cmd_demote)

    p_create = sub.add_parser(
        "create-admin",
        help="Create a new user, their personal family, and promote them.",
    )
    p_create.add_argument("email")
    p_create.add_argument(
        "--name",
        default=None,
        help="Display name (defaults to the local part of the email).",
    )
    p_create.set_defaults(func=cmd_create_admin)

    p_list = sub.add_parser("list-admins", help="List every user with is_instance_admin = true.")
    p_list.set_defaults(func=cmd_list_admins)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    args.func(args)


if __name__ == "__main__":
    main()
