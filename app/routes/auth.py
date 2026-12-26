from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from app import db
from app.models import User

auth_bp = Blueprint("auth", __name__)


def role_required(*roles):
    """Require a signed-in user and, optionally, one of the supplied roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("auth.login"))
            if roles and session.get("role") not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(phone=phone).first()
        if user and user.is_active and user.check_password(password):
            session.clear()
            session.update(user_id=user.id, role=user.role, name=user.name)
            return redirect(url_for("main.dashboard"))
        flash("Invalid phone number or password.", "danger")
    return render_template("login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        village = request.form.get("village", "").strip()
        password = request.form.get("password", "")
        if not all((name, phone, village, password)):
            flash("Please complete every field.", "danger")
        elif User.query.filter_by(phone=phone).first():
            flash("An account already uses this phone number.", "warning")
        else:
            user = User(name=name, phone=phone, village=village, role="farmer")
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            flash("Registration complete. Please sign in.", "success")
            return redirect(url_for("auth.login"))
    return render_template("register.html")


@auth_bp.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@auth_bp.get("/auth/health")
def health():
    return {"status": "auth blueprint ready"}
