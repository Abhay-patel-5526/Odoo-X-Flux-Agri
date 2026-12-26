from decimal import Decimal

from app import create_app, db
from app.models import FarmerField, Machine, SmallTool, SparePart, User


def user(name, phone, role, password="farmer123", hourly_wage=None):
    record = User.query.filter_by(phone=phone).first()
    if not record:
        record = User(name=name, phone=phone, role=role)
        record.set_password(password)
        db.session.add(record)
        db.session.flush()
    if role == "operator" and hourly_wage is not None and not record.hourly_wage:
        record.hourly_wage = Decimal(hourly_wage)
    return record


def seed():
    app = create_app()
    with app.app_context():
        user("Dharti Admin", "9999900001", "admin", "admin123")
        user("Ramesh Operator", "9999900002", "operator", "operator123", "150.00")
        user("Suresh Operator", "9999900003", "operator", "operator123", "150.00")
        user("Mahesh Mechanic", "9999900004", "mechanic", "mechanic123")
        for name, phone, field, village, acres, crop in [("Kishan Patel", "9999900011", "Green Farm", "Dharti", "4.50", "Wheat"), ("Meera Devi", "9999900012", "Sunrise Field", "Rampur", "3.00", "Mustard"), ("Arjun Singh", "9999900013", "Canal Plot", "Kheda", "6.25", "Cotton")]:
            farmer = user(name, phone, "farmer")
            if not FarmerField.query.filter_by(farmer_id=farmer.id, name=field).first():
                db.session.add(FarmerField(farmer=farmer, name=field, village=village, area_acres=Decimal(acres), crop=crop))
        for name, category, rate, unit in [("Tractor + Rotavator", "Tractor", "1000", "hour"), ("Seed Drill", "Seeder", "900", "acre"), ("Combine Harvester", "Harvester", "2000", "acre"), ("Straw Reaper", "Harvester Attachment", "1200", "acre")]:
            if not Machine.query.filter_by(name=name).first(): db.session.add(Machine(name=name, category=category, rate=Decimal(rate), rate_unit=unit))
        for name in ("Battery Sprayer", "Water Pump"):
            if not SmallTool.query.filter_by(name=name).first(): db.session.add(SmallTool(name=name, daily_rate=Decimal("300"), deposit=Decimal("1000")))
        for name, number, quantity, reorder, cost in [("Harvester Belt", "HB-001", 4, 2, "1800"), ("Tractor Oil Filter", "TOF-210", 12, 4, "350"), ("Rotavator Blade", "RB-048", 20, 8, "475")]:
            if not SparePart.query.filter_by(name=name).first(): db.session.add(SparePart(name=name, part_number=number, quantity_in_stock=quantity, reorder_level=reorder, unit_cost=Decimal(cost)))
        db.session.commit()
        print("Demo data seeded successfully.")


if __name__ == "__main__":
    seed()
