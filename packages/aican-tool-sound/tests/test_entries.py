from aican_tool_sound.entries import Entry


def test_a_program_reaches_the_programs_the_alarms_and_the_notifications_by_their_names() -> None:
    assert [entry.value for entry in Entry] == ["programs", "alarm", "notification"]
