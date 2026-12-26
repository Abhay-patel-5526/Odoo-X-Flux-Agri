from datetime import date, datetime
from decimal import Decimal

from werkzeug.security import check_password_hash, generate_password_hash

from app import db


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class User(TimestampMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.Enum("admin", "operator", "farmer", "mechanic", name="user_roles"), nullable=False, default="farmer")
    village = db.Column(db.String(120))
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    hourly_wage = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    fields = db.relationship("FarmerField", back_populates="farmer", cascade="all, delete-orphan")
    bookings = db.relationship("Booking", back_populates="farmer", foreign_keys="Booking.farmer_id")
    operated_jobs = db.relationship("JobLog", back_populates="operator", foreign_keys="JobLog.operator_id")
    mechanic_logs = db.relationship("MaintenanceLog", back_populates="mechanic", foreign_keys="MaintenanceLog.mechanic_id")
    tool_checkouts = db.relationship("ToolCheckout", back_populates="borrower", foreign_keys="ToolCheckout.borrower_id")
    payments = db.relationship("Payment", back_populates="received_by", foreign_keys="Payment.received_by_id")
    assigned_bookings = db.relationship("Booking", back_populates="assigned_operator", foreign_keys="Booking.operator_id")
    def set_password(self, password): self.password_hash = generate_password_hash(password)
    def check_password(self, password): return check_password_hash(self.password_hash, password)


class FarmerField(TimestampMixin, db.Model):
    __tablename__ = "farmer_fields"
    id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    village = db.Column(db.String(120), nullable=False)
    area_acres = db.Column(db.Numeric(10, 2), nullable=False)
    crop = db.Column(db.String(120))
    farmer = db.relationship("User", back_populates="fields")
    bookings = db.relationship("Booking", back_populates="field")


class Machine(TimestampMixin, db.Model):
    __tablename__ = "machines"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    category = db.Column(db.String(80), nullable=False)
    registration_number = db.Column(db.String(80), unique=True)
    rate = db.Column(db.Numeric(12, 2), nullable=False)
    rate_unit = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(30), default="available", nullable=False)
    engine_hours = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    billing_mode = db.Column(db.String(20), default="per_acre", nullable=False)
    next_service_hours = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    bookings = db.relationship("Booking", back_populates="machine")
    maintenance_logs = db.relationship("MaintenanceLog", back_populates="machine")
    job_logs = db.relationship("JobLog", back_populates="machine")
    diesel_logs = db.relationship("DieselLog", back_populates="machine")


class SparePart(TimestampMixin, db.Model):
    __tablename__ = "spare_parts"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    part_number = db.Column(db.String(80), unique=True)
    quantity_in_stock = db.Column(db.Integer, default=0, nullable=False)
    reorder_level = db.Column(db.Integer, default=0, nullable=False)
    unit_cost = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    maintenance_logs = db.relationship("MaintenanceLog", back_populates="spare_part")


class MaintenanceLog(TimestampMixin, db.Model):
    __tablename__ = "maintenance_logs"
    id = db.Column(db.Integer, primary_key=True)
    machine_id = db.Column(db.Integer, db.ForeignKey("machines.id"), nullable=False)
    mechanic_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    spare_part_id = db.Column(db.Integer, db.ForeignKey("spare_parts.id"))
    service_date = db.Column(db.Date, default=date.today, nullable=False)
    description = db.Column(db.Text, nullable=False)
    cost = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    log_type = db.Column(db.String(30), default="service", nullable=False)
    status = db.Column(db.String(30), default="open", nullable=False)
    parts_used = db.Column(db.Text)
    machine = db.relationship("Machine", back_populates="maintenance_logs")
    mechanic = db.relationship("User", back_populates="mechanic_logs", foreign_keys=[mechanic_id])
    spare_part = db.relationship("SparePart", back_populates="maintenance_logs")


class Booking(TimestampMixin, db.Model):
    __tablename__ = "bookings"
    id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    field_id = db.Column(db.Integer, db.ForeignKey("farmer_fields.id"))
    machine_id = db.Column(db.Integer, db.ForeignKey("machines.id"), nullable=False)
    operator_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    booking_date = db.Column(db.Date, default=date.today, nullable=False)
    requested_date = db.Column(db.Date, default=date.today, nullable=False)
    scheduled_date = db.Column(db.Date, nullable=False)
    estimated_quantity = db.Column(db.Numeric(10, 2))
    status = db.Column(db.String(30), default="requested", nullable=False)
    notes = db.Column(db.Text)
    queue_position = db.Column(db.Integer, index=True)
    service_type = db.Column(db.String(50), nullable=False, default="tractor_rotavator")
    source = db.Column(db.String(30), nullable=False, default="web")
    is_group_booking = db.Column(db.Boolean, default=False, nullable=False)
    agreed_rate = db.Column(db.Numeric(12, 2))
    hindi_confirmed = db.Column(db.Boolean, default=False, nullable=False)
    scheduled_start = db.Column(db.DateTime)
    scheduled_end = db.Column(db.DateTime)
    farmer = db.relationship("User", back_populates="bookings", foreign_keys=[farmer_id])
    field = db.relationship("FarmerField", back_populates="bookings")
    machine = db.relationship("Machine", back_populates="bookings")
    assigned_operator = db.relationship("User", back_populates="assigned_bookings", foreign_keys=[operator_id])
    job_logs = db.relationship("JobLog", back_populates="booking")
    bills = db.relationship("Bill", back_populates="booking")


class JobLog(TimestampMixin, db.Model):
    __tablename__ = "job_logs"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=False)
    machine_id = db.Column(db.Integer, db.ForeignKey("machines.id"), nullable=False)
    operator_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    quantity_completed = db.Column(db.Numeric(10, 2))
    notes = db.Column(db.Text)
    start_hour_meter = db.Column(db.Numeric(12, 2))
    end_hour_meter = db.Column(db.Numeric(12, 2))
    billable_hours = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    actual_acres = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    photo_path = db.Column(db.String(255))
    farmer_confirmed = db.Column(db.Boolean, default=False, nullable=False)
    confirmed_at = db.Column(db.DateTime)
    booking = db.relationship("Booking", back_populates="job_logs")
    machine = db.relationship("Machine", back_populates="job_logs")
    operator = db.relationship("User", back_populates="operated_jobs", foreign_keys=[operator_id])


class DieselLog(TimestampMixin, db.Model):
    __tablename__ = "diesel_logs"
    id = db.Column(db.Integer, primary_key=True)
    machine_id = db.Column(db.Integer, db.ForeignKey("machines.id"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"))
    log_date = db.Column(db.Date, default=date.today, nullable=False)
    liters = db.Column(db.Numeric(10, 2), nullable=False)
    cost = db.Column(db.Numeric(12, 2), nullable=False)
    meter_reading = db.Column(db.Numeric(12, 2))
    notes = db.Column(db.Text)
    machine = db.relationship("Machine", back_populates="diesel_logs")
    booking = db.relationship("Booking")


class SmallTool(TimestampMixin, db.Model):
    __tablename__ = "small_tools"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    daily_rate = db.Column(db.Numeric(12, 2), nullable=False)
    deposit = db.Column(db.Numeric(12, 2), nullable=False)
    quantity_available = db.Column(db.Integer, default=1, nullable=False)
    status = db.Column(db.String(30), default="available", nullable=False)
    checkouts = db.relationship("ToolCheckout", back_populates="tool")
    @property
    def deposit_amount(self): return self.deposit


class ToolCheckout(TimestampMixin, db.Model):
    __tablename__ = "tool_checkouts"
    id = db.Column(db.Integer, primary_key=True)
    tool_id = db.Column(db.Integer, db.ForeignKey("small_tools.id"), nullable=False)
    borrower_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    checkout_date = db.Column(db.Date, default=date.today, nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    returned_date = db.Column(db.Date)
    deposit_collected = db.Column(db.Numeric(12, 2), nullable=False)
    status = db.Column(db.String(30), default="checked_out", nullable=False)
    condition_out = db.Column(db.Text)
    condition_in = db.Column(db.Text)
    damage_deduction = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    late_fee = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    deposit_refunded = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    tool = db.relationship("SmallTool", back_populates="checkouts")
    borrower = db.relationship("User", back_populates="tool_checkouts", foreign_keys=[borrower_id])


class Bill(TimestampMixin, db.Model):
    __tablename__ = "bills"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=False)
    bill_number = db.Column(db.String(50), unique=True, nullable=False)
    issue_date = db.Column(db.Date, default=date.today, nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    gst_amount = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    status = db.Column(db.String(30), default="unpaid", nullable=False)
    booking = db.relationship("Booking", back_populates="bills")
    payments = db.relationship("Payment", back_populates="bill", cascade="all, delete-orphan")

    @property
    def paid_amount(self):
        return sum((payment.amount for payment in self.payments), Decimal("0"))

    @property
    def balance_due(self):
        return self.amount - self.paid_amount


class Payment(TimestampMixin, db.Model):
    __tablename__ = "payments"
    id = db.Column(db.Integer, primary_key=True)
    bill_id = db.Column(db.Integer, db.ForeignKey("bills.id"), nullable=False)
    received_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    payment_date = db.Column(db.Date, default=date.today, nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    payment_method = db.Column(db.String(30), nullable=False)
    reference_number = db.Column(db.String(100))
    bill = db.relationship("Bill", back_populates="payments")
    received_by = db.relationship("User", back_populates="payments", foreign_keys=[received_by_id])


class FinanceRecord(TimestampMixin, db.Model):
    __tablename__ = "finance_records"
    id = db.Column(db.Integer, primary_key=True)
    record_date = db.Column(db.Date, default=date.today, nullable=False)
    record_type = db.Column(db.String(20), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    description = db.Column(db.Text)
    is_settled = db.Column(db.Boolean, default=False, nullable=False)
