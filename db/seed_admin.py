"""Create the default admin in the existing MySQL database."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.seed import seed_admin

app = create_app()
with app.app_context():
    admin = seed_admin()
    print(f"Admin ready: {admin.username} / password loaded from ADMIN_PASSWORD")
