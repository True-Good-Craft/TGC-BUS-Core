# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Password hashing helpers for future DB-backed auth."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

SCRYPT_SCHEME = "scrypt-v1"
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SALT_BYTES = 16
MIN_PASSWORD_LENGTH = 8

_SUPPORTED_SCRYPT_PARAMETERS = frozenset({(str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P))})
_SALT_B64_LENGTH = 4 * ((SALT_BYTES + 2) // 3)
_HASH_B64_LENGTH = 4 * ((SCRYPT_DKLEN + 2) // 3)
_MAX_ENCODED_HASH_LENGTH = 256


def _b64encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.b64decode(value.encode("ascii"), validate=True)


def hash_password(password: str) -> str:
    validate_password_policy(password)
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return (
        f"{SCRYPT_SCHEME}$n={SCRYPT_N}$r={SCRYPT_R}$p={SCRYPT_P}"
        f"$salt={_b64encode(salt)}$hash={_b64encode(digest)}"
    )


def validate_password_policy(password: str) -> None:
    if not isinstance(password, str) or not password.strip():
        raise ValueError("password_required")
    if len(password.strip()) < MIN_PASSWORD_LENGTH:
        raise ValueError("password_too_short")


def password_scheme(encoded_hash: str) -> str:
    return encoded_hash.split("$", 1)[0]


def _parse_scrypt_hash(encoded_hash: str) -> tuple[int, int, int, bytes, bytes] | None:
    # Hashes may originate in a restored database. Reject oversized or
    # non-canonical inputs before splitting, base64 decoding,
    # or invoking the deliberately expensive scrypt primitive.
    if not encoded_hash or len(encoded_hash) > _MAX_ENCODED_HASH_LENGTH:
        return None
    parts = encoded_hash.split("$")
    if len(parts) != 6 or parts[0] != SCRYPT_SCHEME:
        return None
    values: dict[str, str] = {}
    for part in parts[1:]:
        if "=" not in part:
            return None
        key, value = part.split("=", 1)
        if key in values:
            return None
        values[key] = value
    if set(values) != {"n", "r", "p", "salt", "hash"}:
        return None
    if (values["n"], values["r"], values["p"]) not in _SUPPORTED_SCRYPT_PARAMETERS:
        return None
    try:
        if len(values["salt"]) != _SALT_B64_LENGTH or len(values["hash"]) != _HASH_B64_LENGTH:
            return None
        salt = _b64decode(values["salt"])
        expected = _b64decode(values["hash"])
    except (KeyError, TypeError, ValueError):
        return None
    if len(salt) != SALT_BYTES or len(expected) != SCRYPT_DKLEN:
        return None
    return SCRYPT_N, SCRYPT_R, SCRYPT_P, salt, expected


def verify_password(password: str, encoded_hash: str) -> bool:
    if not isinstance(password, str) or not isinstance(encoded_hash, str):
        return False
    parsed = _parse_scrypt_hash(encoded_hash)
    if parsed is None:
        return False
    n, r, p, salt, expected = parsed
    try:
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(actual, expected)


__all__ = [
    "SCRYPT_SCHEME",
    "MIN_PASSWORD_LENGTH",
    "hash_password",
    "password_scheme",
    "validate_password_policy",
    "verify_password",
]
