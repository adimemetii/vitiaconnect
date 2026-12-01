import argparse
import sys
from datetime import timedelta
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.extensions import db
from app.models import CATEGORIES, Report, ReportStatusHistory, User, utcnow

parser = argparse.ArgumentParser()
parser.add_argument("--reset", action="store_true")
args = parser.parse_args()
app = create_app()

with app.app_context():
    admin = User.query.filter_by(role="admin").first()
    if not admin:
        from app.seed import seed_admin
        admin = seed_admin()
    demo_user = User.query.filter_by(username="demo_user").first()
    if not demo_user:
        demo_user = User(username="demo_user", email="demo@vitiaconnect.local", full_name="Përdorues Demo", role="user")
        demo_user.set_password("demo12345")
        db.session.add(demo_user)
        db.session.flush()
    if args.reset:
        ReportStatusHistory.query.delete()
        Report.query.delete()
        db.session.commit()
    places = [("Viti", 42.321, 21.361), ("Pozheran", 42.281, 21.341), ("Kabash", 42.314, 21.398)]
    rng = Random(42)
    for index in range(18):
        category = CATEGORIES[index % len(CATEGORIES)]
        village, lat, lng = places[index % len(places)]
        created = utcnow() - timedelta(days=rng.randint(1, 60))
        item = Report(user_id=demo_user.id, tracking_code=f"VC-{created.year}-D{index + 1:04d}", title=f"{category} · {village}", description=f"Raportim demo për {category.lower()} në zonën e {village}.", category=category, latitude=lat + rng.uniform(-.008, .008), longitude=lng + rng.uniform(-.008, .008), address_text=village, village=village, status=["pending", "in_review", "in_progress", "resolved"][index % 4], urgency_score=rng.randint(25, 88), created_at=created, updated_at=created)
        db.session.add(item)
        db.session.flush()
        db.session.add(ReportStatusHistory(report_id=item.id, new_status="pending", changed_by=demo_user.id, changed_at=created, note="Raport demo"))
    db.session.commit()
    print(f"Demo ready: {Report.query.count()} reports")
