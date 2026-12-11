import io
from typing import override

from aican.features.control.abilities.authorize_tools.domain.authorization import Question, signature
from aican.features.control.abilities.authorize_tools.implementation.terminal_consent import (
    Given,
    TerminalConsent,
    consent_of,
)
from aican.features.control.domain.tool import Tool


def declared(alias: str, command: str | None, *ways: str, drawing: str | None = None) -> Tool:
    return Tool(
        alias=alias, command=command, declared={}, ways=ways, drawing=drawing, server=None, served=False, variables=()
    )


FIRST = Question(tool=declared("chrono", "chrono", "the MCP server chrono mcp"), commands=())
DRAWN = "from its introspection, without starting it"
DESCRIBED = Question(tool=declared("vlc", None, "the name vlc", "launched by vlc", drawing=DRAWN), commands=())
SERVED = Question(tool=declared("chrono", None, "the MCP server chrono mcp"), commands=())
BOTH = Question(tool=declared("vlc", "vlc", "the name vlc", drawing=DRAWN), commands=())
AGAIN = Question(tool=declared("chrono", "chrono"), commands=(signature("lap", {}), signature("stop", {})))
RUN = "Accepting it lets the assistant and the bridge run it, and draws up its command sheet by running it."


def answered(text: str) -> tuple[TerminalConsent, io.StringIO]:
    shown = io.StringIO()
    return TerminalConsent(incoming=io.StringIO(text), outgoing=shown), shown


class Terminal(io.StringIO):
    @override
    def isatty(self) -> bool:
        return True


def asked_without_a_terminal(text: str) -> tuple[object, str]:
    shown = io.StringIO()
    return consent_of(io.StringIO(text), shown).ask(FIRST), shown.getvalue()


def test_without_a_terminal_nothing_is_asked_and_the_tool_stays_unanswered() -> None:
    assert asked_without_a_terminal("y\n") == (None, "")


def test_in_a_terminal_the_question_is_asked() -> None:
    assert consent_of(Terminal("y\n"), io.StringIO()).ask(FIRST) == "accepted"


def test_a_decision_given_beforehand_answers_without_asking() -> None:
    assert Given(decision="refused").ask(AGAIN) == "refused"


def test_yes_accepts_the_tool() -> None:
    consent, _ = answered("yes\n")
    assert consent.ask(FIRST) == "accepted"


def test_y_in_any_case_accepts_the_tool() -> None:
    consent, _ = answered(" Y \n")
    assert consent.ask(FIRST) == "accepted"


def test_no_refuses_the_tool() -> None:
    consent, _ = answered("no\n")
    assert consent.ask(FIRST) == "refused"


def test_n_refuses_the_tool() -> None:
    consent, _ = answered("n\n")
    assert consent.ask(FIRST) == "refused"


def test_any_other_answer_asks_again_until_the_user_chooses() -> None:
    consent, _ = answered("\nmaybe\nn\n")
    assert consent.ask(FIRST) == "refused"


def test_an_answer_not_understood_says_what_to_answer() -> None:
    consent, shown = answered("maybe\n")
    _ = consent.ask(FIRST)
    assert shown.getvalue().endswith("[y/n] Answer yes or no: ")


def test_the_end_of_the_input_leaves_the_tool_unanswered() -> None:
    consent, _ = answered("maybe\n")
    assert consent.ask(FIRST) is None


def test_a_first_question_says_how_the_tool_is_declared_and_what_accepting_does() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(FIRST)
    assert shown.getvalue() == (
        "chrono is declared with the command chrono, the MCP server chrono mcp.\n"
        "Accepting it lets the assistant and the bridge run it, and draws up its command sheet by running it.\n"
        "Accept chrono? [y/n] "
    )


def test_a_tool_its_source_describes_without_running_it_says_so() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(DESCRIBED)
    assert shown.getvalue() == (
        "vlc is declared with the name vlc, launched by vlc.\n"
        "Accepting it lets the assistant and the bridge use it, and draws up its command sheet from its "
        "introspection, without starting it.\n"
        "Accept vlc? [y/n] "
    )


def accepting(question: Question) -> str:
    consent, shown = answered("y\n")
    _ = consent.ask(question)
    return shown.getvalue().splitlines()[1]


def test_a_tool_its_source_runs_says_so() -> None:
    assert accepting(SERVED) == RUN


def test_a_tool_with_a_command_of_its_own_is_run_whatever_its_source() -> None:
    assert accepting(BOTH) == RUN


def test_a_new_version_lists_its_new_or_changed_commands() -> None:
    consent, shown = answered("y\n")
    _ = consent.ask(AGAIN)
    assert shown.getvalue() == (
        "A new version of chrono brings new or changed commands: lap, stop.\n"
        "Refusing them refuses chrono, which then can no longer be run.\n"
        "Accept chrono with these commands? [y/n] "
    )
