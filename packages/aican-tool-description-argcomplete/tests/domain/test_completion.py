import pytest
from aican_tool_description.commands import NO_HINTS, NO_PARAMETERS, Command
from aican_tool_description_argcomplete.domain.completion import (
    Candidate,
    argcomplete_candidates,
    argcomplete_environment,
    argcomplete_line,
    argcomplete_marked,
    command_of,
    console_script_module,
    module_files,
    python_interpreter,
)

PIP_WRAPPER = (
    "#!/home/me/.local/share/pipx/venvs/pipx/bin/python\n"
    "import re\n"
    "import sys\n"
    "from pipx.main import cli\n"
    "if __name__ == '__main__':\n"
    "    sys.argv[0] = re.sub(r'(-script\\.pyw|\\.exe)?$', '', sys.argv[0])\n"
    "    sys.exit(cli())\n"
)


@pytest.mark.parametrize(
    ("head", "interpreter"),
    [
        (b"#!/usr/bin/python3\nimport sys\n", "/usr/bin/python3"),
        (b"#!/opt/venv/bin/python3.14 -I\n", "/opt/venv/bin/python3.14"),
        (b"#! /opt/venv/bin/python", "/opt/venv/bin/python"),
    ],
)
def test_a_python_script_names_its_interpreter(head: bytes, interpreter: str) -> None:
    assert python_interpreter(head) == interpreter


def test_an_interpreter_path_not_in_utf_8_is_named_with_its_unknown_bytes_replaced() -> None:
    assert python_interpreter(b"#!/opt/caf\xe9/bin/python3\n") == "/opt/caf\ufffd/bin/python3"


@pytest.mark.parametrize(
    "head",
    [
        b"#!/usr/bin/env python3\n",
        b"#!/bin/sh\n",
        b"#!/usr/bin/pythonista\n",
        b"\x7fELF",
        b"import sys\n#!/usr/bin/python3\n",
        b"#!python3\n",
        b"#!\n/usr/bin/python3\n",
    ],
)
def test_a_script_without_an_absolute_python_interpreter_names_none(head: bytes) -> None:
    assert python_interpreter(head) is None


def test_the_argcomplete_mark_is_found_in_the_first_1024_bytes() -> None:
    assert argcomplete_marked(b"#" * 1003 + b"PYTHON_ARGCOMPLETE_OK")


def test_the_argcomplete_mark_past_1024_bytes_does_not_count() -> None:
    assert not argcomplete_marked(b"#" * 1004 + b"PYTHON_ARGCOMPLETE_OK")


def test_a_script_without_the_mark_is_not_marked() -> None:
    assert not argcomplete_marked(b"#!/usr/bin/python3\nimport argcomplete\n")


def test_a_console_script_names_the_module_it_runs() -> None:
    assert console_script_module(PIP_WRAPPER) == "pipx.main"


def test_a_script_importing_a_function_it_does_not_exit_with_is_not_a_console_script() -> None:
    assert console_script_module("from pipx.main import cli\nsys.exit(other())\n") is None


def test_a_script_without_an_import_is_not_a_console_script() -> None:
    assert console_script_module("sys.exit(cli())\n") is None


def test_an_import_inside_a_line_is_not_the_entry_of_a_console_script() -> None:
    assert console_script_module("x = 1; from pipx.main import cli\nsys.exit(cli())\n") is None


def test_a_module_lives_in_its_file_or_in_its_package() -> None:
    assert module_files("pipx.main") == ("pipx/main.py", "pipx/main/__init__.py")


def test_argcomplete_completes_after_the_words_given() -> None:
    assert argcomplete_line("pipx", ("install",)) == "pipx install "


def test_argcomplete_is_asked_for_the_end_of_the_line_into_a_file() -> None:
    assert argcomplete_environment("pipx ", "answer-file") == {
        "_ARGCOMPLETE": "1",
        "_ARGCOMPLETE_SHELL": "fish",
        "_ARGCOMPLETE_IFS": "\n",
        "_ARGCOMPLETE_DFS": "\t",
        "_ARGCOMPLETE_SUPPRESS_SPACE": "1",
        "_ARGCOMPLETE_STDOUT_FILENAME": "answer-file",
        "COMP_LINE": "pipx ",
        "COMP_POINT": "5",
    }


def test_argcomplete_lists_subcommands_but_not_options() -> None:
    assert argcomplete_candidates("install\tInstall a package\n--verbose\tSay more\nlist\t\n") == (
        Candidate(word="install", description="Install a package"),
        Candidate(word="list", description=""),
    )


def test_an_empty_argcomplete_answer_lists_nothing() -> None:
    assert argcomplete_candidates("") == ()


def test_a_command_runs_its_words_after_the_executable() -> None:
    assert command_of("/usr/bin/gh", ("pr", "create"), "Create a pull request") == Command(
        name="pr.create",
        title="pr create",
        description="Create a pull request",
        parameters=NO_PARAMETERS,
        hints=NO_HINTS,
        action={"kind": "argv", "argv": ["/usr/bin/gh", "pr", "create"]},
    )
