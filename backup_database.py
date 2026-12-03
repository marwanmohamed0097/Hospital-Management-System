from datetime import datetime
from pathlib import Path
import sqlite3

project_dir = Path(__file__).resolve().parent
database_path = project_dir / "hospital.db"
backup_dir = project_dir / "backups"

if not database_path.exists():
    raise SystemExit("hospital.db was not found.")

backup_dir.mkdir(exist_ok=True)
timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_path = backup_dir / f"hospital_backup_{timestamp}.db"

with sqlite3.connect(database_path) as source:
    with sqlite3.connect(backup_path) as destination:
        source.backup(destination)

print(f"Backup created: {backup_path}")
