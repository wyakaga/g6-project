"""Session management and argon2 password hashing."""

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

ph = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash password securely using argon2.

    Args:
        password: Plain text password.

    Returns:
        Argon2 password hash string.
    """
    return ph.hash(password)


def verify_password(hashed: str, password: str) -> bool:
    """Verify password against argon2 hash.

    Args:
        hashed: Stored password hash.
        password: Provided plain text password.

    Returns:
        True if password matches hash, False otherwise.
    """
    try:
        return ph.verify(hashed, password)
    except VerifyMismatchError:
        return False
