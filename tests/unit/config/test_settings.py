from pydantic import ValidationError
import pytest

from src.config.settings import AuthConfig, LoggingConfig


def test_log_file_is_off_by_default() -> None:
    # Container-safe default: a file sink must be opted into, never assumed.
    assert LoggingConfig().file_path is None


def test_secure_cookie_refuses_the_public_development_secret() -> None:
    with pytest.raises(ValidationError, match="AUTH__JWT_SECRET"):
        AuthConfig(cookie_secure=True)


def test_secure_cookie_accepts_a_real_secret() -> None:
    AuthConfig(cookie_secure=True, jwt_secret="x" * 48)


def test_development_secret_is_fine_without_a_secure_cookie() -> None:
    AuthConfig(cookie_secure=False)


@pytest.mark.parametrize(
    "setting",
    ["login_attempts_per_name", "login_attempts_per_address", "login_window_seconds"],
)
def test_login_limits_must_be_positive(setting: str) -> None:
    with pytest.raises(ValidationError):
        AuthConfig.model_validate({setting: 0})
