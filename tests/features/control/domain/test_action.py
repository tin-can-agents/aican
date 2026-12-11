from aican.features.control.domain.action import DesktopLaunch, ProgramLaunch, document_of


def test_an_action_is_written_with_its_kind_and_its_fields() -> None:
    assert document_of(DesktopLaunch(entry="/usr/share/applications/vlc.desktop", targets="uris")) == {
        "kind": "desktop-launch",
        "entry": "/usr/share/applications/vlc.desktop",
        "targets": "uris",
    }


def test_a_declared_launch_is_written_with_its_arguments() -> None:
    assert document_of(ProgramLaunch(argv=("cvlc", "--control", "dbus"))) == {
        "kind": "program-launch",
        "argv": ("cvlc", "--control", "dbus"),
    }
