import pytest
from aican_transport_pipewire.domain.defaults import announced

SINK = "update: id:0 key:'default.audio.sink' value:'{ \"name\": \"one\" }' type:'Spa:String:JSON'"


def test_a_default_sink_announced_concerns_the_playback() -> None:
    assert announced(SINK) == ("playback", " value:'{ \"name\": \"one\" }' type:'Spa:String:JSON'")


def test_a_default_source_removed_concerns_the_capture() -> None:
    assert announced("remove: id:0 key:'default.audio.source'") == ("capture", "")


@pytest.mark.parametrize(
    "line",
    ['Found "default" metadata 14', "update: id:0 key:'default.configured.audio.sink' value:'x' type:''"],
)
def test_other_lines_announce_nothing(line: str) -> None:
    assert announced(line) is None
