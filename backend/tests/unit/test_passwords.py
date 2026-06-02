import pytest

from app.shared.exceptions import ValidationFailedError
from app.shared.passwords import hash_password, validate_password, verify_password


def test_short_password_rejected() -> None:
    with pytest.raises(ValidationFailedError):
        validate_password("short1!")


def test_common_password_rejected() -> None:
    with pytest.raises(ValidationFailedError):
        validate_password("password1234")


def test_valid_password_accepted() -> None:
    validate_password("n0nTrivia1PasSword!")


def test_hash_verify_roundtrip() -> None:
    password = "n0nTrivia1PasSword!"
    h = hash_password(password)
    assert h != password
    assert verify_password(password, h)


def test_verify_rejects_wrong_password() -> None:
    h = hash_password("n0nTrivia1PasSword!")
    assert not verify_password("other-password-1234", h)


def test_verify_rejects_malformed_hash() -> None:
    assert not verify_password("x", "not-a-valid-hash")
