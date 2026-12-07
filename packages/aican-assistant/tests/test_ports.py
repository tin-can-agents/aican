from aican_assistant.ports import AgentMessageChunk, Recording


def test_a_reply_may_carry_a_recording_to_play() -> None:
    chunk = AgentMessageChunk(text="Listen.", recording=Recording(name="a.wav", path="/clips/a.wav"), closing=False)
    assert chunk.recording == Recording(name="a.wav", path="/clips/a.wav")
