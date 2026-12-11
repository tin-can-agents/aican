from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from typing import TextIO

    from aican.features.control.abilities.authorize_tools.domain.authorization import Decision, Question
    from aican.features.control.domain.tool import Tool

ANSWERS: Final[dict[str, Decision]] = {"y": "accepted", "yes": "accepted", "n": "refused", "no": "refused"}


def _ways(tool: Tool) -> str:
    own = () if tool.command is None else (f"the command {tool.command}",)
    return ", ".join((*own, *tool.ways))


def _accepting(tool: Tool) -> str:
    if tool.command is not None or tool.drawing is None:
        return "Accepting it lets the assistant and the bridge run it, and draws up its command sheet by running it."
    return f"Accepting it lets the assistant and the bridge use it, and draws up its command sheet {tool.drawing}."


def _question(question: Question) -> str:
    alias = question.tool.alias
    if not question.commands:
        return f"{alias} is declared with {_ways(question.tool)}.\n{_accepting(question.tool)}\nAccept {alias}? [y/n] "
    names = ", ".join(each.name for each in question.commands)
    return (
        f"A new version of {alias} brings new or changed commands: {names}.\n"
        f"Refusing them refuses {alias}, which then can no longer be run.\n"
        f"Accept {alias} with these commands? [y/n] "
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class TerminalConsent:
    incoming: TextIO
    outgoing: TextIO

    def ask(self, question: Question, /) -> Decision | None:
        _ = self.outgoing.write(_question(question))
        _ = self.outgoing.flush()
        for line in self.incoming:
            answer = ANSWERS.get(line.strip().casefold())
            if answer is not None:
                return answer
            _ = self.outgoing.write("Answer yes or no: ")
            _ = self.outgoing.flush()
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Unanswered:
    def ask(self, _question: Question, /) -> Decision | None:
        return None


def consent_of(incoming: TextIO, outgoing: TextIO) -> TerminalConsent | Unanswered:
    if incoming.isatty():
        return TerminalConsent(incoming=incoming, outgoing=outgoing)
    return Unanswered()


@dataclass(frozen=True, slots=True, kw_only=True)
class Given:
    decision: Decision

    def ask(self, _question: Question, /) -> Decision | None:
        return self.decision
