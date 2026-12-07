"""Put a backup in place of the database. Stop the app first.

    cd server
    python -m scripts.restore_backup campus-20261006-020000-auto.db        # a file name from the backups folder
    python -m scripts.restore_backup "C:\path\to\backup.zip"             # or any path

The current database is kept next to it, renamed "before-restore", so nothing is lost."""
import sys
from pathlib import Path

from app import config
from app.services import backup


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    arg = Path(sys.argv[1])
    src = arg if arg.exists() else config.BACKUP_DIR / arg.name
    if not src.is_file():
        print(f"Not found: {sys.argv[1]}")
        return 1
    if input(f"Replace the database with {src.name}? The app must be stopped. Type yes: ").strip().lower() != "yes":
        print("Cancelled.")
        return 1
    try:
        kept = backup.restore(src, backup.db_path())
    except RuntimeError as e:
        print("Not done: " + str(e))
        return 1
    print(f"Done. The old database was kept as {kept.name}. Start the app again.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
