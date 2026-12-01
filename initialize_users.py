"""Interactive GLSS account provisioning. Run only as a trusted database operator."""
import argparse
from getpass import getpass
from pathlib import Path
import tomllib

from argon2 import PasswordHasher
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

ROLES = {
    "Admin": "Full administrative and operational access",
    "Management": "Read-only access to dashboards, reports and operational data",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="Explicit target database name")
    args = parser.parse_args()
    path = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"
    with path.open("rb") as file:
        config = tomllib.load(file)["postgres"]
    options = {"sslmode": config["sslmode"]} if "sslmode" in config else {}
    engine = create_engine(URL.create(
        "postgresql+psycopg", username=config["user"],
        password=config["password"], host=config["host"],
        port=int(config["port"]), database=args.database, query=options,
    ), pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            database = conn.execute(text("SELECT current_database()")).scalar_one()
        if database != args.database:
            raise RuntimeError("Unexpected target database.")
        print(f"Target: {config['host']}:{config['port']} / {database}")
        if input(f"Type {database} to confirm: ").strip() != database:
            print("Cancelled. No changes made.")
            return
        role = {"1": "Admin", "2": "Management"}.get(input("Role (1=Admin, 2=Management): ").strip())
        if role is None:
            raise ValueError("Invalid role.")
        username = input("Username: ").strip()
        email = input("Email: ").strip()
        full_name = input("Full name: ").strip()
        if not username or len(username) > 50:
            raise ValueError("Username must contain 1–50 characters.")
        if not email or '@' not in email or len(email) > 255:
            raise ValueError("Enter a valid email address (maximum 255 characters).")
        if len(full_name) > 150:
            raise ValueError("Full name exceeds 150 characters.")
        password = getpass("Password (minimum 12 characters): ")
        if len(password) < 12 or password != getpass("Confirm password: "):
            raise ValueError("Password too short or confirmation does not match.")
        password_hash = PasswordHasher().hash(password)
        with engine.begin() as conn:
            conn.execute(text("LOCK TABLE app.users IN SHARE ROW EXCLUSIVE MODE"))
            duplicate = conn.execute(text("""
                SELECT 1 FROM app.users
                WHERE lower(username) = lower(:username) OR lower(email) = lower(:email)
            """), {"username": username, "email": email}).first()
            if duplicate:
                raise ValueError("Username or email already exists. No account overwritten.")
            for name, description in ROLES.items():
                conn.execute(text("""
                    INSERT INTO app.roles (role_name, description)
                    VALUES (:name, :description) ON CONFLICT (role_name) DO NOTHING
                """), {"name": name, "description": description})
            user_id = conn.execute(text("""
                INSERT INTO app.users (username, email, full_name, password_hash, is_active)
                VALUES (:username, :email, :full_name, :password_hash, TRUE)
                RETURNING user_id
            """), {"username": username, "email": email, "full_name": full_name or None,
                   "password_hash": password_hash}).scalar_one()
            conn.execute(text("""
                INSERT INTO app.user_roles (user_id, role_id)
                SELECT :user_id, role_id FROM app.roles WHERE role_name = :role
            """), {"user_id": user_id, "role": role})
        print(f"Account created successfully: {username} ({role})")
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        raise SystemExit(f"Initialization stopped: {exc}") from None
    except SQLAlchemyError:
        raise SystemExit("Database operation failed. Check connectivity, schema and permissions. Uncommitted changes rolled back.") from None
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Initialization cancelled.") from None
