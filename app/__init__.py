import os

from dotenv import load_dotenv
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text

db = SQLAlchemy()


def create_app():
    """Create and configure the Dharti Agri Rentals application."""
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-key")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///dharti.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    os.makedirs(app.instance_path, exist_ok=True)
    db.init_app(app)

    from app.routes.auth import auth_bp
    from app.routes.main import main_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)

    with app.app_context():
        from app import models  # noqa: F401
        db.create_all()
        # Keep the existing SQLite database compatible as phases add fields.
        if "village" not in {column["name"] for column in inspect(db.engine).get_columns("users")}:
            with db.engine.begin() as connection:
                connection.execute(text("ALTER TABLE users ADD COLUMN village VARCHAR(120)"))
        booking_columns = {column["name"] for column in inspect(db.engine).get_columns("bookings")}
        additions = {
            "operator_id": "INTEGER", "requested_date": "DATE", "queue_position": "INTEGER",
            "service_type": "VARCHAR(50)", "source": "VARCHAR(30)", "is_group_booking": "BOOLEAN DEFAULT 0",
            "agreed_rate": "NUMERIC(12, 2)", "hindi_confirmed": "BOOLEAN DEFAULT 0",
            "scheduled_start": "DATETIME", "scheduled_end": "DATETIME",
        }
        with db.engine.begin() as connection:
            for name, definition in additions.items():
                if name not in booking_columns:
                    connection.execute(text(f"ALTER TABLE bookings ADD COLUMN {name} {definition}"))
        model_additions = {
            "users": {"hourly_wage": "NUMERIC(12, 2) DEFAULT 0"},
            "machines": {"engine_hours": "NUMERIC(12, 2) DEFAULT 0", "billing_mode": "VARCHAR(20) DEFAULT 'per_acre'", "next_service_hours": "NUMERIC(12, 2) DEFAULT 0"},
            "job_logs": {"start_hour_meter": "NUMERIC(12, 2)", "end_hour_meter": "NUMERIC(12, 2)", "billable_hours": "NUMERIC(12, 2) DEFAULT 0", "actual_acres": "NUMERIC(10, 2) DEFAULT 0", "photo_path": "VARCHAR(255)", "farmer_confirmed": "BOOLEAN DEFAULT 0", "confirmed_at": "DATETIME"},
            "diesel_logs": {"booking_id": "INTEGER"},
            "bills": {"gst_amount": "NUMERIC(12, 2) DEFAULT 0"},
            "maintenance_logs": {"log_type": "VARCHAR(30) DEFAULT 'service'", "status": "VARCHAR(30) DEFAULT 'open'", "parts_used": "TEXT"},
            "tool_checkouts": {"condition_out": "TEXT", "condition_in": "TEXT", "damage_deduction": "NUMERIC(12, 2) DEFAULT 0", "late_fee": "NUMERIC(12, 2) DEFAULT 0", "deposit_refunded": "NUMERIC(12, 2) DEFAULT 0"},
            "finance_records": {"is_settled": "BOOLEAN DEFAULT 0"},
        }
        with db.engine.begin() as connection:
            for table, additions in model_additions.items():
                columns = {column["name"] for column in inspect(db.engine).get_columns(table)}
                for name, definition in additions.items():
                    if name not in columns:
                        connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
            connection.execute(text("UPDATE machines SET billing_mode = 'per_hour' WHERE name = 'Tractor + Rotavator'"))
    return app
