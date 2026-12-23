"""Print a password hash for AUTH_PASSWORD_HASH. Read the password from stdin."""

from __future__ import annotations

import getpass
import sys

from app.modules.auth.passwords import hash_password


def main() -> None:
    if sys.stdin.isatty():
        password = getpass.getpass("Password: ")
    else:
        password = sys.stdin.read().rstrip("\n")
    print(hash_password(password))


if __name__ == "__main__":
    main()
