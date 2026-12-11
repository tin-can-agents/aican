from aican_completion.domain.environment import neutral


def test_a_program_inherits_only_the_path_and_the_home_in_a_neutral_locale_without_colour() -> None:
    assert neutral({"PATH": "/usr/bin", "HOME": "/home/someone", "DISPLAY": ":0", "LANG": "fr_FR.UTF-8"}) == {
        "PATH": "/usr/bin",
        "HOME": "/home/someone",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
        "TERM": "dumb",
    }


def test_what_is_not_set_is_left_out() -> None:
    assert neutral({"PATH": "/usr/bin"}) == {
        "PATH": "/usr/bin",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
        "TERM": "dumb",
    }
