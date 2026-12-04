"""Repair report-photo paths and create display variants after deployment changes.

Run after the database migration, preferably with ``--dry-run`` first:
    python scripts/repair_report_photos.py --dry-run
"""

import argparse
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.extensions import db
from app.models import Report
from app.services.photos import PHOTO_MIME_TYPES, create_display_copy, display_filename, find_photo


parser = argparse.ArgumentParser()
parser.add_argument("--dry-run", action="store_true")
args = parser.parse_args()

app = create_app()

with app.app_context():
    upload_folder = Path(app.config["UPLOAD_FOLDER"])
    upload_folder.mkdir(parents=True, exist_ok=True)
    legacy_folder = Path(app.root_path) / "static" / "uploads"
    fixed = 0
    missing = []

    for report in Report.query.filter(Report.photo_path.isnot(None)).order_by(Report.id.asc()).all():
        location = find_photo(report.photo_path, upload_folder, legacy_folder)
        if not location:
            missing.append((report.id, report.photo_path))
            continue
        source_folder, filename = location
        target = upload_folder / filename
        if source_folder.resolve() != upload_folder.resolve() and not target.exists():
            shutil.copy2(source_folder / filename, target)
        display_path = upload_folder / display_filename(filename)
        width, height = create_display_copy(target, display_path)
        report.photo_path = filename
        report.photo_display_path = display_path.name
        report.photo_width = width
        report.photo_height = height
        report.photo_mime = PHOTO_MIME_TYPES.get(Path(filename).suffix.lower())
        fixed += 1

    if args.dry_run:
        db.session.rollback()
    else:
        db.session.commit()

    print(f"Photo records repaired: {fixed}{' (dry run)' if args.dry_run else ''}")
    if missing:
        print("Missing files:")
        for report_id, photo_path in missing:
            print(f"  report_id={report_id} photo_path={photo_path}")
