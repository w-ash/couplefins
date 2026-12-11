from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from src.domain.entities.service_token import ServiceToken
from src.domain.exceptions import ValidationError
from src.domain.service_tokens import (
    ROLES,
    RoleSpec,
    check_scopes,
    compose,
    expiring_soon,
    expiry,
    is_long_lived,
    role_spec,
    token_hash,
    well_formed,
)
from src.infrastructure.auth.service_token_secrets import new_service_token

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
LONG_AGO = NOW - timedelta(days=80)


@pytest.fixture
def roles(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        ROLES, "test", RoleSpec("test", "t", ("a:read", "a:write"), ("a:read",))
    )
    monkeypatch.setitem(
        ROLES,
        "agent",
        RoleSpec("agent", "t", ("a:read",), ("a:read",), for_person=True, named=True),
    )


class TestFormat:
    def test_new_token_is_well_formed(self) -> None:
        token = new_service_token()
        assert token.startswith("cfns_")
        assert len(token) == 5 + 32 + 6
        assert well_formed(token)

    def test_bad_checksum_is_refused(self) -> None:
        token = compose("A" * 32)
        broken = token[:-1] + ("0" if token[-1] != "0" else "1")
        assert well_formed(token)
        assert not well_formed(broken)

    @pytest.mark.parametrize(
        "token",
        ["", "cfns_", "ghp_" + "A" * 38, "cfns_" + "A" * 37, "cfns_" + "!" * 38],
    )
    def test_malformed(self, token: str) -> None:
        assert not well_formed(token)

    def test_hash_is_sha256_hex(self) -> None:
        assert len(token_hash("x")) == 64


class TestRoles:
    def test_unknown_role(self, roles: None) -> None:
        with pytest.raises(ValidationError, match="Unknown role"):
            role_spec("nobody")

    def test_agent_roles_share_a_spec(self, roles: None) -> None:
        assert role_spec("agent:checker").name == "agent"
        with pytest.raises(ValidationError, match="agent:<name>"):
            role_spec("agent")
        with pytest.raises(ValidationError, match="agent:<name>"):
            role_spec("agent:Bad Name")

    def test_default_scopes_are_the_preselected(self, roles: None) -> None:
        assert check_scopes("test", None) == ("a:read",)

    def test_scope_outside_role_is_refused(self, roles: None) -> None:
        with pytest.raises(ValidationError, match="b:read"):
            check_scopes("test", ("a:read", "b:read"))

    def test_empty_scopes_refused(self, roles: None) -> None:
        with pytest.raises(ValidationError, match="at least one"):
            check_scopes("test", ())


class TestExpiry:
    def test_default_is_90_days(self) -> None:
        assert expiry(None, NOW) == NOW + timedelta(days=90)

    def test_choices(self) -> None:
        assert expiry("7d", NOW) == NOW + timedelta(days=7)
        assert expiry("365d", NOW) == NOW + timedelta(days=365)

    def test_date_ends_that_day(self) -> None:
        at = expiry(date(2027, 1, 1), NOW)
        assert at.date() == date(2027, 1, 1)
        assert at.hour == 23

    @pytest.mark.parametrize("choice", ["2y", date(2028, 1, 1), date(2026, 12, 9)])
    def test_refused(self, choice: str | date) -> None:
        with pytest.raises(ValidationError):
            expiry(choice, NOW)

    def test_long_lived_is_above_90_days(self) -> None:
        assert not is_long_lived(NOW, NOW + timedelta(days=90))
        assert is_long_lived(NOW, NOW + timedelta(days=365))

    def test_warning_window_is_14_days(self) -> None:
        assert expiring_soon(NOW + timedelta(days=14), NOW, LONG_AGO)
        assert not expiring_soon(NOW + timedelta(days=15), NOW, LONG_AGO)
        assert not expiring_soon(NOW - timedelta(days=1), NOW, LONG_AGO)


def _token(**changes: object) -> ServiceToken:
    fields: dict[str, object] = {
        "id": uuid4(),
        "name": "job",
        "role": "test",
        "scopes": ("a:read",),
        "for_person_id": None,
        "token_hash": "0" * 64,
        "last_four": "abcd",
        "note": "",
        "created_at": NOW - timedelta(days=1),
        "created_by_person_id": None,
        "expires_at": NOW + timedelta(days=10),
        "last_used_at": None,
        "last_used_route": None,
        "rotated_from_id": None,
        "overlap_ends_at": None,
        "revoked_at": None,
        "revoked_by_person_id": None,
        "failed_uses": 0,
        "last_failed_at": None,
        "last_failed_reason": None,
    }
    fields.update(changes)
    return ServiceToken(**fields)  # type: ignore[arg-type]


class TestState:
    def test_live(self) -> None:
        assert _token().state(NOW) == "live"

    def test_expired(self) -> None:
        assert _token(expires_at=NOW).state(NOW) == "expired"

    def test_revoked_wins(self) -> None:
        assert _token(revoked_at=NOW, expires_at=NOW).state(NOW) == "revoked"

    def test_overlap_then_superseded(self) -> None:
        rotated = _token(overlap_ends_at=NOW + timedelta(days=1))
        assert rotated.state(NOW) == "overlap"
        assert rotated.works(NOW)
        assert rotated.state(NOW + timedelta(days=1)) == "superseded"
        assert not rotated.works(NOW + timedelta(days=1))

    def test_failed_counts(self) -> None:
        failed = _token().failed(NOW, "expired").failed(NOW, "expired")
        assert failed.failed_uses == 2
        assert failed.last_failed_reason == "expired"


def test_a_short_lived_token_warns_only_in_its_last_half() -> None:
    created = NOW - timedelta(days=1)
    expires = created + timedelta(days=7)
    assert not expiring_soon(expires, NOW, created)
    assert expiring_soon(expires, created + timedelta(days=4), created)
    assert expiring_soon(NOW + timedelta(days=10), NOW, NOW - timedelta(days=80))
