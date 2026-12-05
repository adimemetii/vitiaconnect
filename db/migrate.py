"""Inspect the existing MySQL schema, then apply the idempotent schema.sql."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.extensions import db

app = create_app()
schema_path = Path(__file__).with_name("schema.sql")

with app.app_context():
    with db.engine.connect() as connection:
        tables = connection.exec_driver_sql("SHOW TABLES").fetchall()
        print("Existing tables:", ", ".join(row[0] for row in tables) or "(none)")
        for row in tables:
            table = row[0].replace("`", "")
            print(f"\nDESCRIBE {table}")
            for column in connection.exec_driver_sql(f"DESCRIBE `{table}`").fetchall():
                print(" ", " | ".join(str(value) for value in column))
        sql = "\n".join(line for line in schema_path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("--"))
        for statement in sql.split(";"):
            statement = statement.strip()
            if statement:
                connection.exec_driver_sql(statement)
        # Additive compatibility for an older users table; this remains safe on repeat runs.
        full_name = connection.exec_driver_sql("SHOW COLUMNS FROM `users` LIKE 'full_name'").fetchone()
        if not full_name:
            connection.exec_driver_sql("ALTER TABLE `users` ADD COLUMN `full_name` VARCHAR(160) NOT NULL DEFAULT '' AFTER `email`")
        department = connection.exec_driver_sql("SHOW COLUMNS FROM `reports` LIKE 'department'").fetchone()
        if not department:
            connection.exec_driver_sql("ALTER TABLE `reports` ADD COLUMN `department` VARCHAR(120) NULL AFTER `village`")
        photo_columns = {
            "photo_display_path": "VARCHAR(255) NULL AFTER `photo_path`",
            "photo_source_path": "VARCHAR(255) NULL AFTER `photo_display_path`",
            "photo_url": "VARCHAR(1024) NULL AFTER `photo_source_path`",
            "photo_display_url": "VARCHAR(1024) NULL AFTER `photo_url`",
            "photo_width": "INT UNSIGNED NULL AFTER `photo_display_url`",
            "photo_height": "INT UNSIGNED NULL AFTER `photo_width`",
            "photo_mime": "VARCHAR(80) NULL AFTER `photo_height`",
            "photo_blob": "LONGBLOB NULL AFTER `photo_mime`",
            "photo_display_blob": "LONGBLOB NULL AFTER `photo_blob`",
        }
        for column, definition in photo_columns.items():
            if not connection.exec_driver_sql(f"SHOW COLUMNS FROM `reports` LIKE '{column}'").fetchone():
                connection.exec_driver_sql(f"ALTER TABLE `reports` ADD COLUMN `{column}` {definition}")
        connection.commit()
    print("Schema applied successfully. No database was created or dropped.")
