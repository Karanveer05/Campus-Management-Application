import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from . import config


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


TEMP_ROUNDS = 6       # a temporary password from the owner's list: 10 random characters (about 57 bits) that must be changed at the first sign-in, so a lighter hash is
                      # enough (about 3 ms instead of 190 ms), which lets an upload of 50,000 students finish in minutes, not hours. A person's own password keeps the full cost.


def hash_temp_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt(rounds=TEMP_ROUNDS)).decode()


def hash_temp_passwords(passwords: list[str]) -> list[str]:
    """Many temporary passwords at once, on several threads (bcrypt lets the others run while it works)."""
    import os
    from concurrent.futures import ThreadPoolExecutor
    if len(passwords) < 50:
        return [hash_temp_password(p) for p in passwords]
    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as ex:
        return list(ex.map(hash_temp_password, passwords, chunksize=64))


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def create_token(user_id: int, role: str, token_version: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=config.JWT_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "role": role, "tv": token_version, "sid": secrets.token_hex(12), "exp": exp},   # sid: this one sign-in, so Logout ends only it
                      config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])


def create_challenge(user_id: int, token_version: int) -> str:
    """Proof that the password was right; only good for finishing two-step sign-in within 10 minutes."""
    exp = datetime.now(timezone.utc) + timedelta(minutes=10)
    return jwt.encode({"sub": str(user_id), "tv": token_version, "kind": "2fa", "exp": exp}, config.JWT_SECRET, algorithm=config.JWT_ALGORITHM)


def decode_challenge(token: str) -> dict:
    data = jwt.decode(token, config.JWT_SECRET, algorithms=[config.JWT_ALGORITHM])
    if data.get("kind") != "2fa":
        raise jwt.InvalidTokenError("not a challenge")
    return data
