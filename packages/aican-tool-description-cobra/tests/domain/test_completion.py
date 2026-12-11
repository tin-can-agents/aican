from aican_tool_description.commands import NO_HINTS, NO_PARAMETERS, Command
from aican_tool_description_cobra.domain.completion import (
    Candidate,
    cobra_argv,
    cobra_candidates,
    command_of,
    speaks_cobra,
)

GH_ROOT = (
    "alias\tCreate command shortcuts\n"
    "completion\tGenerate shell completion scripts\n"
    "help\tHelp about any command\n"
    "pr\tManage pull requests\n"
    ":4\n"
)


def test_a_go_binary_built_with_cobra_speaks_cobra() -> None:
    assert speaks_cobra(b"\x7fELF....github.com/spf13/cobra....__complete....")


def test_a_script_quoting_cobra_is_not_a_cobra_binary() -> None:
    assert not speaks_cobra(b"#!/bin/sh\n# github.com/spf13/cobra __complete\n")


def test_a_binary_without_the_completion_command_does_not_speak_cobra() -> None:
    assert not speaks_cobra(b"\x7fELF....github.com/spf13/cobra....")


def test_a_binary_without_cobra_does_not_speak_cobra() -> None:
    assert not speaks_cobra(b"\x7fELF....__complete....")


def test_cobra_is_asked_for_what_follows_the_words_given() -> None:
    assert cobra_argv("/usr/bin/gh", ("pr",)) == ("/usr/bin/gh", "__complete", "pr", "")


def test_cobra_lists_its_subcommands_with_their_descriptions() -> None:
    assert cobra_candidates(GH_ROOT) == (
        Candidate(word="alias", description="Create command shortcuts"),
        Candidate(word="pr", description="Manage pull requests"),
    )


def test_a_subcommand_may_come_without_a_description() -> None:
    assert cobra_candidates("start\n:4\n") == (Candidate(word="start", description=""),)


def test_cobra_flags_and_active_help_are_not_commands() -> None:
    assert cobra_candidates("--repo\tSelect a repository\n_activeHelp_ Give a title\n\nstart\n:0\n") == (
        Candidate(word="start", description=""),
    )


def test_an_answer_without_a_directive_is_not_cobra() -> None:
    assert cobra_candidates("start\nstop\n") is None


def test_an_empty_answer_is_not_cobra() -> None:
    assert cobra_candidates("") is None


def test_a_directive_must_be_a_whole_line_of_digits() -> None:
    assert cobra_candidates("start\n:4 done\n") is None


def test_an_error_directive_lists_nothing() -> None:
    assert cobra_candidates("start\n:5\n") is None


def test_a_directive_without_the_error_bit_lists_the_commands() -> None:
    assert cobra_candidates("start\n:6\n") == (Candidate(word="start", description=""),)


def test_a_command_runs_its_words_after_the_executable() -> None:
    assert command_of("/usr/bin/gh", ("pr", "create"), "Create a pull request") == Command(
        name="pr.create",
        title="pr create",
        description="Create a pull request",
        parameters=NO_PARAMETERS,
        hints=NO_HINTS,
        action={"kind": "argv", "argv": ["/usr/bin/gh", "pr", "create"]},
    )
