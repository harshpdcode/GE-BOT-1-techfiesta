"""Administrative CLI commands (first admin bootstrap without hardcoded passwords)."""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid

from apps.api.database import Base, SessionLocal, get_engine
from apps.api.models import AuditLog, User
from apps.api.services.auth_service import hash_password, normalize_email, normalize_phone


def cmd_create_admin(args: argparse.Namespace) -> int:
    Base.metadata.create_all(bind=get_engine())
    phone = normalize_phone(args.phone) if args.phone else None
    email = normalize_email(args.email) if args.email else None
    if not phone and not email:
        phone_in = input("Admin 10-digit mobile phone (optional if email provided): ").strip()
        email_in = input("Admin email (optional if phone provided): ").strip()
        phone = normalize_phone(phone_in) if phone_in else None
        email = normalize_email(email_in) if email_in else None
    if not phone and not email:
        print("Error: provide at least a valid phone number or email.", file=sys.stderr)
        return 1

    name = (args.name or input("Admin full name: ")).strip() or "GE-BOT-1 Admin"
    pw = args.password or getpass.getpass("Admin password (min 8 chars): ")
    if not args.password:
        pw2 = getpass.getpass("Confirm password: ")
        if pw != pw2:
            print("Error: passwords do not match.", file=sys.stderr)
            return 1

    pw_hash = hash_password(pw)
    db = SessionLocal()
    try:
        if phone and db.query(User).filter(User.phone == phone).first():
            print("Error: user with that phone already exists.", file=sys.stderr)
            return 1
        if email and db.query(User).filter(User.email == email).first():
            print("Error: user with that email already exists.", file=sys.stderr)
            return 1
        uid = f"adm_{uuid.uuid4().hex[:10]}"
        u = User(
            id=uid,
            name=name,
            phone=phone,
            email=email,
            password_hash=pw_hash,
            role="admin",
            is_active=True,
            is_agronomist=bool(args.agronomist),
            onboarding_status="completed",
            language=args.language,
            simulated=False,
        )
        db.add(u)
        db.add(
            AuditLog(
                actor_role="cli",
                actor_id="cli",
                action="cli_create_admin",
                target_type="user",
                target_id=uid,
                details_json=f'{{"agronomist": {str(bool(args.agronomist)).lower()}}}',
            )
        )
        db.commit()
        print(f"Created admin user id={uid} role=admin agronomist={bool(args.agronomist)}")
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m apps.api.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p_adm = sub.add_parser("create-admin", help="Create an administrator account securely")
    p_adm.add_argument("--name", default="")
    p_adm.add_argument("--phone", default="")
    p_adm.add_argument("--email", default="")
    p_adm.add_argument("--password", default="", help="Avoid passing via shell history in production; omit to prompt")
    p_adm.add_argument("--agronomist", action="store_true", help="Grant is_agronomist flag to resolve escalated cases")
    p_adm.add_argument("--language", default="en")
    p_adm.set_defaults(func=cmd_create_admin)

    ns = parser.parse_args(argv)
    return int(ns.func(ns))


if __name__ == "__main__":
    raise SystemExit(main())
