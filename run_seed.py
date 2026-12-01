from app import create_app
from app.seed import seed_admin

app = create_app()
with app.app_context():
    seed_admin()
    print("Admin seeded successfully.")
