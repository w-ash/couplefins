import secrets

from src.domain.service_tokens import BASE62, RANDOM_LENGTH, compose


def new_service_token() -> str:
    """A new service token: 32 characters from the OS's secure random source."""
    return compose("".join(secrets.choice(BASE62) for _ in range(RANDOM_LENGTH)))
