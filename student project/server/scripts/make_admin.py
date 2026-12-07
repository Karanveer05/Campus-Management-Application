"""Make a teacher an admin (or take it away): admins upload the college documents the search-bar assistant answers from.

    cd server
    python -m scripts.make_admin teacher@college.edu            # make admin
    python -m scripts.make_admin teacher@college.edu --remove   # take it away
"""
import sys

from sqlalchemy import select

from app.database import SessionLocal
from app.models import User


def main(argv: list[str]) -> int:
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == argv[0].lower()))
        if not u or u.role != "teacher":
            print("No teacher account has that e-mail address.")
            return 1
        u.is_admin = "--remove" not in argv
        db.commit()
        print(f"{u.name} ({u.email}) is {'now' if u.is_admin else 'no longer'} an admin.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
