from src.application.use_cases.auth import end_sessions
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import make_mock_uow


async def test_end_sessions_raises_the_session_number() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", session_version=7)
    uow.persons.get_by_id.return_value = alice

    await end_sessions(uow, alice.id)

    assert uow.persons.save.call_args[0][0].session_version == 8
    uow.commit.assert_called_once()
