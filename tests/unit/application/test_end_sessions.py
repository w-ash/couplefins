from src.application.use_cases.auth import end_sessions
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import make_mock_uow


async def test_end_sessions_raises_the_session_number_and_unlinks_apple() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", session_version=7, apple_sub="alices-apple")
    uow.persons.lock.return_value = alice

    await end_sessions(uow, alice.id)

    saved = uow.persons.save.call_args[0][0]
    assert (saved.session_version, saved.apple_sub) == (8, None)
    uow.commit.assert_called_once()
