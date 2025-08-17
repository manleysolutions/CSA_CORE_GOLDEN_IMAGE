#!/usr/bin/env python3
import os, json, getpass, sys
from werkzeug.security import generate_password_hash

ROOT = f"/home/{os.getenv('USER','pi')}/csav1-core"
USERS = f"{ROOT}/users.json"

VALID_ROLES = ["installer", "auditor", "tech"]

def load_users():
    if not os.path.exists(USERS):
        return {}
    with open(USERS, "r") as f:
        try:
            return json.load(f)
        except Exception:
            return {}

def save_users(users):
    tmp = USERS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(users, f, indent=2)
    os.replace(tmp, USERS)

def main():
    print("=== Create/Update CSA Dashboard User ===")
    username = input("Username: ").strip()
    if not username:
        print("Username required"); sys.exit(1)

    role = input("Role [installer|auditor|tech]: ").strip().lower()
    if role not in VALID_ROLES:
        print("Invalid role. Choose from:", ", ".join(VALID_ROLES)); sys.exit(1)

    password = getpass.getpass("Password: ").strip()
    confirm  = getpass.getpass("Confirm Password: ").strip()
    if password != confirm:
        print("Passwords do not match"); sys.exit(1)

    users = load_users()
    users[username] = {
        "role": role,
        "pw_hash": generate_password_hash(password)
    }
    save_users(users)
    print(f"User '{username}' with role '{role}' saved to {USERS}")

if __name__ == "__main__":
    main()
