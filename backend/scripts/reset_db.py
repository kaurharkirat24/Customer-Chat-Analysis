"""Drop and recreate every table. DESTROYS ALL DATA.

Usage (from the backend/ folder):
    python -m scripts.reset_db          # asks for confirmation
    python -m scripts.reset_db --yes    # no prompt (e.g. in a container)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.engine import make_url

from app.core.config import settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args()

    target = make_url(settings.database_url.get_secret_value()).render_as_string(hide_password=True)
    print(f"Target database: {target}")
    if not args.yes:
        answer = input("This will DELETE ALL DATA. Type 'reset' to continue: ")
        if answer.strip() != "reset":
            print("Aborted.")
            sys.exit(1)

    # Importing models registers every table on Base.metadata.
    from models import Base, engine

    print("Dropping all tables...")
    Base.metadata.drop_all(bind=engine)
    print("Creating all tables...")
    Base.metadata.create_all(bind=engine)
    print("Database reset complete.")


if __name__ == "__main__":
    main()
