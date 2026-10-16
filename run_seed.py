from app import create_app
from app.seed import seed_admin
from app.extensions import db

app = create_app()
with app.app_context():
    seed_admin()
    print("Admin seeded successfully.")
