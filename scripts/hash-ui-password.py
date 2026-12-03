#!/usr/bin/env python3
"""Print an ADMIN_PASSWORD_HASH value for code/.env.

Usage:
    python3 scripts/hash-ui-password.py            # prompts for the password
    python3 scripts/hash-ui-password.py 'secret'   # non-interactive

The hash is scrypt (stdlib), formatted as `scrypt:<salt_hex>:<digest_hex>`.
Colons instead of `$` keep docker compose from expanding the value.
"""

import argparse
import getpass
import hashlib
import secrets


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32
    )
    return f"scrypt:{salt.hex()}:{digest.hex()}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("password", nargs="?", help="password to hash")
    args = parser.parse_args()

    password = args.password or getpass.getpass("Password: ")
    if not password:
        parser.error("password must not be empty")

    print(hash_password(password))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
