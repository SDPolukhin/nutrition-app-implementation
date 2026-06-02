import bcrypt

from app.config import get_settings

_MIN_PASSWORD_LENGTH = 12


# Small built-in blocklist. Swap for a SecLists-style file mount once
# this stack grows beyond a dev prototype.
_COMMON_PASSWORDS = frozenset(
    {
        "password",
        "password1",
        "password12",
        "password123",
        "password1234",
        "passw0rd",
        "passw0rd1234",
        "letmein",
        "welcome",
        "qwerty",
        "qwerty123",
        "admin",
        "administrator",
        "iloveyou",
        "abc123",
        "monkey",
        "dragon",
        "football",
        "baseball",
        "sunshine",
        "princess",
        "trustno1",
        "welcome1",
        "welcome123",
        "letmein1",
        "letmein123",
        "changeme",
        "123456789012",
        "qwertyuiopasdf",
    }
)


def validate_password(password: str) -> None:
    from app.shared.exceptions import ValidationFailedError

    if len(password) < _MIN_PASSWORD_LENGTH:
        raise ValidationFailedError(
            f"Password must be at least {_MIN_PASSWORD_LENGTH} characters",
            {"field": "password", "rule": "min_length"},
        )
    if password.lower() in _COMMON_PASSWORDS:
        raise ValidationFailedError(
            "Password is too common",
            {"field": "password", "rule": "blocklist"},
        )


def hash_password(password: str) -> str:
    settings = get_settings()
    salt = bcrypt.gensalt(rounds=settings.bcrypt_cost)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False
