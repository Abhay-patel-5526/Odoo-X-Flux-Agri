import os
import csv
import io
from datetime import date, datetime
from decimal import Decimal

from flask import Blueprint, Response, current_app, flash, redirect, render_template, request, session, url_for
from sqlalchemy import func
from werkzeug.utils import secure_filename

from app import db
from app.models import Bill, Booking, DieselLog, FarmerField, FinanceRecord, JobLog, Machine, MaintenanceLog, Payment, SmallTool, SparePart, ToolCheckout, User
from app.routes.auth import role_required

main_bp = Blueprint("main", __name__)

SERVICE_MACHINES = {
    "tractor_rotavator": "Tractor + Rotavator",
    "seed_drill": "Seed Drill",
    "combine_harvester": "Combine Harvester",
    "straw_reaper": "Straw Reaper",
}


@main_bp.get("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("main.dashboard"))
    return render_template("index.html")


@main_bp.get("/dashboard")
@role_required("admin", "operator", "farmer", "mechanic")
def dashboard():
    user = User.query.get_or_404(session["user_id"])
    context = {"role": user.role, "user": user}

    if user.role == "admin":
        bills = Bill.query.all()
        context.update(
            total_revenue=sum((bill.paid_amount for bill in bills), Decimal("0")),
            pending_dues=sum((bill.balance_due for bill in bills), Decimal("0")),
            active_bookings=Booking.query.filter(Booking.status.in_(["requested", "confirmed", "in_progress"])).count(),
            service_machines=Machine.query.filter(Machine.status.in_(["service_due", "breakdown"])).all(),
        )
    elif user.role == "operator":
        context["jobs"] = JobLog.query.filter_by(operator_id=user.id).filter(
            JobLog.created_at >= date.today()
        ).order_by(JobLog.created_at.desc()).all()
    elif user.role == "farmer":
        bookings = Booking.query.filter_by(farmer_id=user.id).order_by(Booking.scheduled_date.asc()).all()
        bills = Bill.query.join(Booking).filter(Booking.farmer_id == user.id).all()
        context.update(
            bookings=bookings,
            fields=FarmerField.query.filter_by(farmer_id=user.id).all(),
            pending_bill_total=sum((bill.balance_due for bill in bills), Decimal("0")),
        )
    else:
        context.update(
            breakdowns=MaintenanceLog.query.join(Machine).filter(Machine.status == "breakdown").all(),
            low_stock=SparePart.query.filter(SparePart.quantity_in_stock <= SparePart.reorder_level).all(),
        )
    return render_template("dashboard.html", **context)


@main_bp.route("/farmers", methods=["GET", "POST"])
@role_required("admin")
def farmers():
    if request.method == "POST":
        farmer_id = request.form.get("farmer_id", type=int)
        if not farmer_id:
            name, phone = request.form.get("name", "").strip(), request.form.get("phone", "").strip()
            if not name or not phone:
                flash("Choose a farmer or supply a name and phone number.", "danger")
                return redirect(url_for("main.farmers"))
            farmer = User.query.filter_by(phone=phone).first()
            if not farmer:
                farmer = User(name=name, phone=phone, role="farmer", village=request.form.get("village", "").strip())
                farmer.set_password("farmer123")
                db.session.add(farmer)
                db.session.flush()
        else:
            farmer = User.query.filter_by(id=farmer_id, role="farmer").first_or_404()
        try:
            acres = Decimal(request.form.get("area_acres", ""))
        except Exception:
            flash("Enter a valid field size in acres.", "danger")
            return redirect(url_for("main.farmers"))
        db.session.add(FarmerField(farmer=farmer, name=request.form.get("field_name", "").strip(), village=request.form.get("village", "").strip(), area_acres=acres, crop=request.form.get("current_crop", "").strip()))
        db.session.commit()
        flash("Saved farmer field in acres.", "success")
        return redirect(url_for("main.farmers"))
    return render_template("farmers.html", farmers=User.query.filter_by(role="farmer").order_by(User.name).all())


@main_bp.route("/my-fields", methods=["GET", "POST"])
@role_required("farmer")
def my_fields():
    farmer = User.query.get_or_404(session["user_id"])
    if request.method == "POST":
        try:
            acres = Decimal(request.form.get("area_acres", ""))
            if acres <= 0:
                raise ValueError
        except Exception:
            flash("Enter a valid field size in acres.", "danger")
        else:
            name = request.form.get("field_name", "").strip()
            village = request.form.get("village", "").strip()
            if not name or not village:
                flash("Field name and village are required.", "danger")
            else:
                db.session.add(FarmerField(farmer=farmer, name=name, village=village, area_acres=acres, crop=request.form.get("current_crop", "").strip()))
                db.session.commit()
                flash("Your field was saved in acres.", "success")
                return redirect(url_for("main.my_fields"))
    return render_template("my_fields.html", fields=FarmerField.query.filter_by(farmer_id=farmer.id).order_by(FarmerField.name).all())


@main_bp.get("/bookings")
@role_required("admin", "farmer")
def bookings():
    queue = Booking.query.order_by(Booking.queue_position.asc(), Booking.id.asc()).all()
    return render_template("bookings.html", queue=queue, machines=Machine.query.order_by(Machine.name).all(), operators=User.query.filter_by(role="operator").order_by(User.name).all())


@main_bp.route("/bookings/new", methods=["GET", "POST"])
@role_required("admin", "farmer")
def new_booking():
    current = User.query.get_or_404(session["user_id"])
    if request.method == "POST":
        farmer = current if current.role == "farmer" else User.query.filter_by(id=request.form.get("farmer_id", type=int), role="farmer").first()
        if not farmer:
            flash("Select a farmer.", "danger")
            return redirect(url_for("main.new_booking"))
        field_id = request.form.get("field_id", type=int)
        field = FarmerField.query.filter_by(id=field_id, farmer_id=farmer.id).first() if field_id else None
        if not field:
            try:
                field = FarmerField(farmer=farmer, name=request.form.get("quick_field_name", "").strip(), village=request.form.get("quick_village", "").strip(), area_acres=Decimal(request.form.get("quick_area_acres", "")), crop=request.form.get("quick_crop", "").strip())
                if not field.name or not field.village:
                    raise ValueError
                db.session.add(field)
                db.session.flush()
            except Exception:
                db.session.rollback()
                flash("Choose a saved field or enter complete quick-field details in acres.", "danger")
                return redirect(url_for("main.new_booking"))
        service = request.form.get("service_type")
        machine = Machine.query.filter_by(name=SERVICE_MACHINES.get(service)).first()
        if not machine:
            flash("The selected service machine is unavailable.", "danger")
            return redirect(url_for("main.new_booking"))
        try:
            requested = datetime.strptime(request.form.get("requested_date"), "%Y-%m-%d").date()
        except (TypeError, ValueError):
            flash("Provide a valid requested date.", "danger")
            return redirect(url_for("main.new_booking"))
        next_position = (db.session.query(func.max(Booking.queue_position)).scalar() or 0) + 1
        agreed_rate = request.form.get("agreed_rate", "").strip() or None
        booking = Booking(farmer=farmer, field=field, machine=machine, booking_date=requested, requested_date=requested, scheduled_date=requested, queue_position=next_position, service_type=service, source=request.form.get("source"), is_group_booking=bool(request.form.get("is_group_booking")), agreed_rate=Decimal(agreed_rate) if agreed_rate else None, hindi_confirmed=True, status="requested")
        db.session.add(booking)
        db.session.commit()
        service_label = service.replace("_", " ").title()
        flash(f"नमस्ते {farmer.name}, आपकी बुकिंग #{booking.id} ({service_label}) {requested} के लिए दर्ज हो गई है। आपका कतार नंबर: {next_position}।", "success")
        return redirect(url_for("main.bookings"))
    farmers_list = User.query.filter_by(role="farmer").order_by(User.name).all() if current.role == "admin" else [current]
    return render_template("booking_form.html", farmers=farmers_list, fields=FarmerField.query.filter_by(farmer_id=current.id).all() if current.role == "farmer" else [], services=SERVICE_MACHINES)


def _parse_slot(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M") if value else None


def _has_conflict(booking, machine_id, operator_id, start, end):
    if not start or not end or start >= end:
        return "Scheduled end must be after scheduled start."
    base = Booking.query.filter(Booking.id != booking.id, Booking.status.in_(["assigned", "in_progress"]), Booking.scheduled_start < end, Booking.scheduled_end > start)
    if base.filter_by(machine_id=machine_id).first():
        return "This machine already has an overlapping assigned booking."
    if base.filter_by(operator_id=operator_id).first():
        return "This operator already has an overlapping assigned booking."
    return None


@main_bp.post("/bookings/<int:booking_id>/assign")
@role_required("admin")
def assign_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    machine_id, operator_id = request.form.get("machine_id", type=int), request.form.get("operator_id", type=int)
    machine, operator = Machine.query.get(machine_id), User.query.filter_by(id=operator_id, role="operator").first()
    try:
        start, end = _parse_slot(request.form.get("scheduled_start")), _parse_slot(request.form.get("scheduled_end"))
    except ValueError:
        start = end = None
    if not machine or not operator:
        flash("Choose a valid machine and operator.", "danger")
    else:
        conflict = _has_conflict(booking, machine.id, operator.id, start, end)
        if conflict:
            flash(conflict, "danger")
        else:
            booking.machine, booking.assigned_operator, booking.scheduled_start, booking.scheduled_end, booking.status = machine, operator, start, end, "assigned"
            db.session.commit()
            flash(f"Booking #{booking.id} assigned successfully.", "success")
    return redirect(url_for("main.bookings"))


@main_bp.post("/bookings/<int:booking_id>/reschedule")
@role_required("admin")
def reschedule_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    try:
        booking.requested_date = datetime.strptime(request.form.get("requested_date"), "%Y-%m-%d").date()
        start, end = _parse_slot(request.form.get("scheduled_start")), _parse_slot(request.form.get("scheduled_end"))
    except (TypeError, ValueError):
        flash("Use valid requested and scheduled dates.", "danger")
        return redirect(url_for("main.bookings"))
    if start and end:
        conflict = _has_conflict(booking, booking.machine_id, booking.operator_id, start, end)
        if conflict:
            flash(conflict, "danger")
            return redirect(url_for("main.bookings"))
        booking.scheduled_start, booking.scheduled_end, booking.status = start, end, "assigned"
    else:
        booking.status = "rescheduled"
    db.session.commit()
    flash(f"Booking #{booking.id} rescheduled.", "success")
    return redirect(url_for("main.bookings"))


@main_bp.get("/jobs")
@role_required("admin", "operator")
def jobs():
    query = Booking.query.filter(Booking.status.in_(["assigned", "in_progress", "completed"]))
    if session["role"] == "operator":
        query = query.filter_by(operator_id=session["user_id"])
    return render_template("jobs.html", jobs=query.order_by(Booking.scheduled_start.desc()).all())


def _can_access_job(booking):
    return session["role"] == "admin" or booking.operator_id == session["user_id"]


@main_bp.route("/jobs/<int:booking_id>/log", methods=["GET", "POST"])
@role_required("admin", "operator")
def job_log(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    if not _can_access_job(booking):
        return ("Forbidden", 403)
    log = JobLog.query.filter_by(booking_id=booking.id).order_by(JobLog.id.desc()).first()
    if request.method == "POST":
        try:
            start = Decimal(request.form.get("start_hour_meter") or "0")
            end = Decimal(request.form.get("end_hour_meter") or "0")
            acres = Decimal(request.form.get("actual_acres") or "0")
            if end and end < start:
                raise ValueError
        except Exception:
            flash("Hour meter values must be valid and end cannot precede start.", "danger")
            return redirect(url_for("main.job_log", booking_id=booking.id))
        hours = end - start if end and start else Decimal("0")
        if not log:
            log = JobLog(booking=booking, machine=booking.machine, operator_id=booking.operator_id)
            db.session.add(log)
        prior_hours = log.billable_hours or Decimal("0")
        log.start_hour_meter, log.end_hour_meter, log.billable_hours, log.actual_acres = start or None, end or None, hours, acres
        photo = request.files.get("photo")
        if photo and photo.filename:
            filename = f"job_{booking.id}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{secure_filename(photo.filename)}"
            directory = os.path.join(current_app.static_folder, "uploads")
            os.makedirs(directory, exist_ok=True)
            photo.save(os.path.join(directory, filename))
            log.photo_path = f"uploads/{filename}"
        booking.status = "in_progress"
        booking.machine.engine_hours = (booking.machine.engine_hours or Decimal("0")) + hours - prior_hours
        liters, cost = request.form.get("diesel_liters", "").strip(), request.form.get("diesel_cost", "").strip()
        if liters or cost:
            try:
                db.session.add(DieselLog(machine=booking.machine, booking=booking, liters=Decimal(liters), cost=Decimal(cost), notes="Job log diesel fill"))
            except Exception:
                db.session.rollback()
                flash("Diesel liters and cost must both be valid.", "danger")
                return redirect(url_for("main.job_log", booking_id=booking.id))
        db.session.commit()
        flash("Job progress and diesel fill saved.", "success")
        return redirect(url_for("main.job_log", booking_id=booking.id))
    return render_template("job_log.html", booking=booking, log=log)


@main_bp.post("/jobs/<int:booking_id>/confirm")
@role_required("operator", "farmer", "admin")
def confirm_job(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    if session["role"] == "farmer" and booking.farmer_id != session["user_id"]:
        return ("Forbidden", 403)
    if session["role"] == "operator" and booking.operator_id != session["user_id"]:
        return ("Forbidden", 403)
    log = JobLog.query.filter_by(booking_id=booking.id).order_by(JobLog.id.desc()).first()
    if not log:
        flash("Record the job log before confirming it.", "danger")
        return redirect(url_for("main.jobs"))
    log.farmer_confirmed, log.confirmed_at, booking.status = True, datetime.utcnow(), "completed"
    if not Bill.query.filter_by(booking_id=booking.id).first():
        rate = booking.agreed_rate if booking.agreed_rate is not None else booking.machine.rate
        quantity = log.billable_hours if booking.machine.billing_mode == "per_hour" else (log.actual_acres or booking.field.area_acres)
        amount = Decimal(rate) * Decimal(quantity)
        db.session.add(Bill(booking=booking, bill_number=f"DAR-{booking.id:05d}", amount=amount, gst_amount=Decimal("0.00"), status="unpaid"))
    db.session.commit()
    flash("Farmer confirmation recorded and 0% GST bill generated.", "success")
    return redirect(url_for("main.bills") if session["role"] != "operator" else url_for("main.jobs"))


@main_bp.route("/diesel", methods=["GET", "POST"])
@role_required("admin", "operator")
def diesel():
    if request.method == "POST":
        machine = Machine.query.get_or_404(request.form.get("machine_id", type=int))
        booking_id = request.form.get("booking_id", type=int)
        try:
            db.session.add(DieselLog(machine=machine, booking_id=booking_id, liters=Decimal(request.form.get("liters")), cost=Decimal(request.form.get("cost")), notes=request.form.get("notes", "")))
            db.session.commit()
            flash("Diesel fill recorded.", "success")
        except Exception:
            db.session.rollback()
            flash("Enter valid diesel liters and cost.", "danger")
        return redirect(url_for("main.diesel"))
    return render_template("diesel.html", logs=DieselLog.query.order_by(DieselLog.log_date.desc(), DieselLog.id.desc()).all(), machines=Machine.query.order_by(Machine.name).all(), bookings=Booking.query.order_by(Booking.id.desc()).all())


@main_bp.get("/bills")
@role_required("admin", "farmer")
def bills():
    query = Bill.query.join(Booking)
    if session["role"] == "farmer":
        query = query.filter(Booking.farmer_id == session["user_id"])
    return render_template("bills.html", bills=query.order_by(Bill.issue_date.desc()).all())


@main_bp.post("/bills/<int:bill_id>/pay")
@role_required("admin")
def pay_bill(bill_id):
    bill = Bill.query.get_or_404(bill_id)
    try:
        amount = Decimal(request.form.get("amount"))
        if amount <= 0 or amount > bill.balance_due:
            raise ValueError
        mode = request.form.get("mode")
        if mode not in {"cash", "upi"}:
            raise ValueError
    except Exception:
        flash("Use a positive payment no greater than the balance, with cash or UPI.", "danger")
        return redirect(url_for("main.bills"))
    db.session.add(Payment(bill=bill, received_by_id=session["user_id"], amount=amount, payment_method=mode))
    db.session.flush()
    bill.status = "paid" if bill.balance_due == 0 else "partial"
    db.session.commit()
    flash("Payment recorded.", "success")
    return redirect(url_for("main.bills"))

@main_bp.route('/tools', methods=['GET'])
@role_required('admin')
def tools_view():
    return render_template('tools.html', tools=SmallTool.query.all(), farmers=User.query.filter_by(role='farmer').all(), today=date.today())

@main_bp.post('/tools/checkout')
@role_required('admin')
def checkout_tool():
    tool=SmallTool.query.get_or_404(request.form.get('tool_id',type=int)); farmer=User.query.filter_by(id=request.form.get('farmer_id',type=int),role='farmer').first_or_404()
    if tool.status!='available': flash('Tool is not available.','danger')
    else:
        checkout=ToolCheckout(tool=tool,borrower=farmer,due_date=datetime.strptime(request.form['due_date'],'%Y-%m-%d').date(),condition_out=request.form.get('condition_out',''),deposit_collected=Decimal(request.form.get('deposit_amount','1000')))
        tool.status='checked_out'; db.session.add(checkout); db.session.commit(); flash('Tool checked out.','success')
    return redirect(url_for('main.tools_view'))

@main_bp.post('/tools/<int:checkout_id>/return')
@role_required('admin')
def return_tool(checkout_id):
    checkout=ToolCheckout.query.get_or_404(checkout_id); damage=Decimal(request.form.get('damage_deduction') or '0'); overdue=max(0,(date.today()-checkout.due_date).days); checkout.late_fee=Decimal(overdue)*checkout.tool.daily_rate; checkout.damage_deduction=damage; checkout.deposit_refunded=max(Decimal('0'),checkout.deposit_collected-checkout.late_fee-damage); checkout.condition_in=request.form.get('condition_in',''); checkout.returned_date=date.today(); checkout.status='returned'; checkout.tool.status='damaged' if damage else 'available'; db.session.commit(); flash('Return recorded.','success'); return redirect(url_for('main.tools_view'))

@main_bp.get('/machines')
@role_required('admin','mechanic')
def machines(): return render_template('machines.html',machines=Machine.query.all(),parts=SparePart.query.all())

@main_bp.post('/machines/<int:machine_id>/breakdown')
@role_required('operator','admin','mechanic')
def breakdown(machine_id):
    machine=Machine.query.get_or_404(machine_id); db.session.add(MaintenanceLog(machine=machine,mechanic_id=session['user_id'],description=request.form.get('description','Breakdown reported'),log_type='breakdown',status='open')); machine.status='breakdown'; waiting=Booking.query.filter_by(machine_id=machine.id).filter(Booking.status.in_(['requested','assigned'])).count(); db.session.commit(); flash(f'Breakdown logged. Notify {waiting} waiting booking(s)/farmers.','warning'); return redirect(url_for('main.machines'))

@main_bp.post('/machines/<int:machine_id>/repair')
@role_required('mechanic','admin')
def repair(machine_id):
    machine=Machine.query.get_or_404(machine_id); part_id=request.form.get('spare_part_id',type=int); part=SparePart.query.get(part_id) if part_id else None; qty=request.form.get('part_quantity',type=int) or 0
    if part and qty: part.quantity_in_stock=max(0,part.quantity_in_stock-qty)
    for log in MaintenanceLog.query.filter_by(machine_id=machine.id,log_type='breakdown',status='open').all(): log.status='resolved'; log.parts_used=request.form.get('parts_used',''); log.cost=Decimal(request.form.get('cost') or '0')
    if request.form.get('next_service_hours'): machine.next_service_hours=Decimal(request.form['next_service_hours'])
    machine.status='available'; db.session.commit(); flash('Machine repaired and returned to service.','success'); return redirect(url_for('main.machines'))

@main_bp.post('/reaper-followup/<int:booking_id>')
@role_required('admin')
def reaper_followup(booking_id):
    old=Booking.query.get_or_404(booking_id)
    if old.service_type!='combine_harvester': flash('Follow-up is only for combine harvester jobs.','danger')
    else:
        machine=Machine.query.filter_by(name='Straw Reaper').first(); pos=(db.session.query(func.max(Booking.queue_position)).scalar() or 0)+1; db.session.add(Booking(farmer=old.farmer,field=old.field,machine=machine,booking_date=date.today(),requested_date=date.today(),scheduled_date=date.today(),queue_position=pos,service_type='straw_reaper',source='follow_up',status='requested')); db.session.commit(); flash('Straw Reaper follow-up booking created.','success')
    return redirect(url_for('main.bookings'))

@main_bp.get('/payroll')
@role_required('admin')
def payroll():
    operators=User.query.filter_by(role='operator').all(); data=[(u,sum((j.billable_hours or 0 for j in JobLog.query.filter_by(operator_id=u.id).all()),Decimal('0'))) for u in operators]; return render_template('payroll.html',data=data)

@main_bp.post('/payroll/<int:user_id>/wage')
@role_required('admin')
def update_operator_wage(user_id):
    operator = User.query.filter_by(id=user_id, role='operator').first_or_404()
    try:
        wage = Decimal(request.form.get('hourly_wage', ''))
        if wage < 0:
            raise ValueError
    except Exception:
        flash('Enter a valid non-negative hourly wage.', 'danger')
    else:
        operator.hourly_wage = wage
        db.session.commit()
        flash(f'{operator.name} hourly wage updated.', 'success')
    return redirect(url_for('main.payroll'))

@main_bp.post('/payroll/<int:user_id>/pay')
@role_required('admin')
def payroll_pay(user_id):
    u=User.query.filter_by(id=user_id,role='operator').first_or_404(); hours=sum((j.billable_hours or 0 for j in JobLog.query.filter_by(operator_id=u.id).all()),Decimal('0')); db.session.add(FinanceRecord(record_type='operator_payout',category='Payroll',amount=hours*(u.hourly_wage or 0),description=f'Payout for {u.name}',is_settled=True)); db.session.commit(); flash('Operator payout recorded.','success'); return redirect(url_for('main.payroll'))

@main_bp.route('/finance',methods=['GET','POST'])
@role_required('admin')
def finance():
    if request.method=='POST': db.session.add(FinanceRecord(record_type=request.form['record_type'],category=request.form.get('category',''),amount=Decimal(request.form['amount']),description=request.form.get('description',''),is_settled=bool(request.form.get('is_settled')))); db.session.commit(); flash('Finance record added.','success'); return redirect(url_for('main.finance'))
    return render_template('finance.html',records=FinanceRecord.query.order_by(FinanceRecord.record_date.desc()).all())

@main_bp.post('/finance/<int:record_id>/toggle')
@role_required('admin')
def finance_toggle(record_id):
    r=FinanceRecord.query.get_or_404(record_id); r.is_settled=not r.is_settled; db.session.commit(); return redirect(url_for('main.finance'))

def _report_rows():
    rows=[]
    for m in Machine.query.all():
        income=sum((b.amount for b in Bill.query.join(Booking).filter(Booking.machine_id==m.id).all()),Decimal('0')); diesel=sum((d.cost for d in DieselLog.query.filter_by(machine_id=m.id).all()),Decimal('0')); repairs=sum((x.cost for x in MaintenanceLog.query.filter_by(machine_id=m.id).all()),Decimal('0')); jobs=Booking.query.filter_by(machine_id=m.id).filter(Booking.status.in_(['completed','assigned'])).count(); rows.append((m,income,diesel+repairs,jobs))
    return rows

@main_bp.get('/reports')
@role_required('admin')
def reports():
    dues={}
    for bill in Bill.query.all(): dues[bill.booking.field.village]=dues.get(bill.booking.field.village,Decimal('0'))+bill.balance_due
    return render_template('reports.html',rows=_report_rows(),dues=dues)

@main_bp.get('/reports/export')
@role_required('admin')
def reports_export():
    out=io.StringIO(); writer=csv.writer(out); writer.writerow(['Machine','Income','Running Cost','Net','Completed/Assigned Jobs'])
    for m,income,cost,jobs in _report_rows(): writer.writerow([m.name,income,cost,income-cost,jobs])
    return Response(out.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=machine_profitability.csv'})
