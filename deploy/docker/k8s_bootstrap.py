"""Cluster init step: apply pending migrations and make sure the login account exists.

Runs as an initContainer before the API starts. Both steps are idempotent:
Database.initialize() takes an advisory lock and skips applied migrations, and
create_user() leaves an existing account (and its password) untouched.
The account comes from CLOUDRCA_LOGIN_EMAIL / CLOUDRCA_LOGIN_PASSWORD (a Kubernetes Secret).
"""

import json
import os
import sys
import time

from backend.config import load_settings
from backend.database import Database


def main():
    try:
        database = Database(load_settings())
    except ValueError:
        sys.exit("Bootstrap: DATABASE_URL invalid or missing; credentials withheld.")
    for attempt in range(30):
        try:
            database.initialize()
            break
        except Exception:
            # PostgreSQL may still be starting after a scale-up; retry for about a minute.
            time.sleep(2)
    else:
        sys.exit("Bootstrap: PostgreSQL unreachable; credentials and raw errors withheld.")
    email = os.environ.get("CLOUDRCA_LOGIN_EMAIL", "").strip()
    password = os.environ.get("CLOUDRCA_LOGIN_PASSWORD", "")
    created = False
    if email and len(password) >= 12:
        database.create_user(email, password)
        created = True
    database.engine.dispose()
    print(json.dumps({"schema_initialized": True, "login_account_ensured": created}), flush=True)


if __name__ == "__main__":
    main()
