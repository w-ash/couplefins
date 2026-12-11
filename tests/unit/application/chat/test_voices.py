from src.application.chat.voices import VOICE_NAMES, VOICES


def test_fiona_has_examples_and_rules() -> None:
    voice = VOICES["fiona"]
    assert voice["identity"]
    assert voice["voice_examples"]
    assert voice["rules"]


def test_standard_is_identity_only() -> None:
    voice = VOICES["standard"]
    assert voice["identity"]
    assert voice["voice_examples"] == []
    assert voice["rules"] == []


def test_voice_names_are_lowercase() -> None:
    assert {"fiona", "standard"} == VOICE_NAMES
    assert all(name == name.lower() for name in VOICE_NAMES)


def test_fiona_identity_under_budget() -> None:
    """Fiona identity should be concise — roughly 200 tokens (~300 words max)."""
    word_count = len(VOICES["fiona"]["identity"].split())
    assert word_count < 300
