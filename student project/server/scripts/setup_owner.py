"""Register the college and its one owner. Run once:

    cd server
    python -m scripts.setup_owner

It asks for the college's official details and the owner's name, email and password. The owner then signs in from the "Owner" tab of the login page. Only one owner can exist.
For a script, give everything as options (see --help); the password may also be set in the OWNER_PASSWORD environment variable."""
import argparse
import getpass
import os
import sys

from app.database import Base, SessionLocal, engine
from app.services import org
from app.services.migrate import ensure_columns

FIELDS = [("name", "College name *"), ("short_name", "Short name (for example GNDEC)"), ("code", "College code"), ("affiliation", "Affiliated to (university)"), ("address", "Address"), ("city", "City *"),
          ("state", "State"), ("pincode", "PIN code"), ("official_email", "Official college email *"), ("phone", "Phone"), ("website", "Website"), ("principal", "Principal"), ("established", "Year established")]


def main() -> int:
    ap = argparse.ArgumentParser(description="Register the college and its one owner.")
    for key, _ in FIELDS:
        ap.add_argument("--" + key.replace("_", "-"))
    ap.add_argument("--owner-name")
    ap.add_argument("--owner-email")
    ap.add_argument("--no-default-departments", action="store_true", help="do not add the usual list of departments")
    a = ap.parse_args()
    Base.metadata.create_all(engine)
    ensure_columns(engine, Base.metadata)
    interactive = sys.stdin.isatty() and a.name is None                          # giving --name means everything is on the command line: nothing is asked
    college = {}
    for key, label in FIELDS:
        v = getattr(a, key)
        college[key] = v if v is not None else (input(label + ": ") if interactive else "")
    owner_name = a.owner_name or (input("Owner's full name *: ") if interactive else "")
    owner_email = a.owner_email or (input("Owner's email (used to sign in) *: ") if interactive else "")
    password = os.getenv("OWNER_PASSWORD") or (getpass.getpass("Owner's password (8 or more characters) *: ") if interactive else "")
    with SessionLocal() as db:
        try:
            owner = org.create_owner(db, college, owner_name, owner_email, password, defaults=not a.no_default_departments)
        except ValueError as e:
            print("Not done: " + str(e))
            return 1
    print(f"Done. {college['name']} is registered and {owner.name} is its owner.\nSign in at the app with the Owner tab and the email {owner.email}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
