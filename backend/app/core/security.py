"""Password hashing and session tokens."""

import asyncio
import hashlib
import secrets

from pwdlib import PasswordHash

_passwords = PasswordHash.recommended()  # Argon2: slow on purpose, so guessing is expensive

# Compared against when an email has no account, so both cases take the same time.
_DUMMY_HASH = _passwords.hash(secrets.token_urlsafe())


async def hash_password(password: str) -> str:
    # In a thread: hashing takes a moment, and must not freeze everyone else's requests.
    return await asyncio.to_thread(_passwords.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    matches = await asyncio.to_thread(_passwords.verify, password, password_hash or _DUMMY_HASH)
    return matches and password_hash is not None


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    # A fast hash is fine here: tokens are long and random, so they can't be guessed.
    return hashlib.sha256(token.encode()).digest()
