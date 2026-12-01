"""GLSS portfolio-demo authentication. Not a production identity service."""
import time
import streamlit as st
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from sqlalchemy import text

PASSWORD_HASHER = PasswordHasher()
SESSION_SECONDS = 30 * 60


def write_audit(conn, user_id, action, entity_type=None, entity_id=None):
    conn.execute(text("""
        INSERT INTO app.audit_log (user_id, action, entity_type, entity_id)
        VALUES (:user_id, :action, :entity_type, :entity_id)
    """), {"user_id": user_id, "action": action,
           "entity_type": entity_type, "entity_id": entity_id})


def get_identity(engine, username, password):
    """Return authenticated Admin/Management identity or None."""
    with engine.connect() as conn:
        row = conn.execute(text("""
            SELECT u.user_id, u.username, u.full_name, u.password_hash,
                   u.is_active, r.role_name
            FROM app.users AS u
            JOIN app.user_roles AS ur ON ur.user_id = u.user_id
            JOIN app.roles AS r ON r.role_id = ur.role_id
            WHERE lower(u.username) = lower(:username)
              AND r.role_name IN ('Admin', 'Management')
        """), {"username": username}).mappings().all()
    # This demo supports one role per account; ambiguous assignments are denied.
    if len(row) != 1 or not row[0]["is_active"]:
        return None
    user = row[0]
    try:
        if not PASSWORD_HASHER.verify(user["password_hash"], password):
            return None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return None
    return {"user_id": user["user_id"], "username": user["username"],
            "full_name": user["full_name"], "role": user["role_name"]}


def current_identity(engine):
    identity = st.session_state.get("glss_identity")
    if not identity:
        return None
    now = time.monotonic()
    if now - st.session_state.get("glss_last_activity", 0) > SESSION_SECONDS:
        logout()
        return None
    # Recheck account status and role against PostgreSQL on each rerun.
    with engine.connect() as conn:
        roles = conn.execute(text("""
            SELECT r.role_name FROM app.users u
            JOIN app.user_roles ur ON ur.user_id = u.user_id
            JOIN app.roles r ON r.role_id = ur.role_id
            WHERE u.user_id = :user_id AND u.is_active = TRUE
              AND r.role_name IN ('Admin', 'Management')
        """), {"user_id": identity["user_id"]}).scalars().all()
    if len(roles) != 1 or roles[0] != identity["role"]:
        logout()
        return None
    st.session_state["glss_last_activity"] = now
    return identity


def logout(engine=None):
    identity = st.session_state.get("glss_identity")
    if engine is not None and identity:
        with engine.begin() as conn:
            write_audit(conn, identity["user_id"], "LOGOUT", "SESSION")
    # Clear all widget data, not just the authentication flag.
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def require_login(engine):
    identity = current_identity(engine)
    if identity:
        return identity
    st.title("📦 GLSS Supply Chain Management")
    st.subheader("Secure login")
    st.caption("Portfolio demonstration — Admin and Management accounts")
    with st.form("glss_login_form", clear_on_submit=True):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        now = time.monotonic()
        window = st.session_state.get("glss_login_window", now)
        if now - window > 60:
            st.session_state["glss_login_window"] = now
            st.session_state["glss_login_failures"] = 0
        if st.session_state.get("glss_login_failures", 0) >= 5:
            st.error("Too many attempts in this session. Try again in one minute.")
        else:
            user = get_identity(engine, username.strip(), password)
            if user:
                with engine.begin() as conn:
                    conn.execute(text("""
                        UPDATE app.users SET last_login_at = NOW()
                        WHERE user_id = :user_id
                    """), {"user_id": user["user_id"]})
                    write_audit(conn, user["user_id"], "LOGIN_SUCCESS", "SESSION")
                st.session_state["glss_identity"] = user
                st.session_state["glss_last_activity"] = now
                st.session_state["glss_login_failures"] = 0
                st.rerun()
            else:
                st.session_state["glss_login_failures"] = st.session_state.get("glss_login_failures", 0) + 1
                st.session_state.setdefault("glss_login_window", now)
                with engine.begin() as conn:
                    write_audit(conn, None, "LOGIN_FAILED", "SESSION")
                st.error("Invalid username or password.")
    st.stop()


def require_admin(engine):
    """Guard each operational write function, not only Streamlit navigation."""
    identity = current_identity(engine)
    if not identity or identity["role"] != "Admin":
        raise PermissionError("Only an authenticated GLSS Admin can post transactions.")
    return identity
