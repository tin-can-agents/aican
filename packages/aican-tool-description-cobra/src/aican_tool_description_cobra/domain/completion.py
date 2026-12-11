import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_tool_description.commands import NO_HINTS, NO_PARAMETERS, Command

if TYPE_CHECKING:
    from collections.abc import Sequence

ELF: Final = b"\x7fELF"
COBRA_MARKS: Final = (b"github.com/spf13/cobra", b"__complete")
COBRA_DIRECTIVE: Final = re.compile(r":(\d+)")
COBRA_ERROR: Final = 1
COBRA_BUILT_INS: Final = frozenset({"help", "completion"})
COBRA_ACTIVE_HELP: Final = "_activeHelp_"


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    word: str
    description: str


def _candidate(line: str) -> Candidate:
    word, _, description = line.partition("\t")
    return Candidate(word=word, description=description.strip())


def _is_command(candidate: Candidate) -> bool:
    return bool(candidate.word) and not candidate.word.startswith("-")


def speaks_cobra(content: bytes) -> bool:
    return content.startswith(ELF) and all(mark in content for mark in COBRA_MARKS)


def cobra_argv(executable: str, words: Sequence[str]) -> tuple[str, ...]:
    return (executable, "__complete", *words, "")


def cobra_candidates(output: str) -> tuple[Candidate, ...] | None:
    lines = output.splitlines()
    directive = COBRA_DIRECTIVE.fullmatch(lines[-1]) if lines else None
    if directive is None or int(directive[1]) & COBRA_ERROR:
        return None
    candidates = (_candidate(line) for line in lines[:-1] if not line.startswith(COBRA_ACTIVE_HELP))
    return tuple(each for each in candidates if _is_command(each) and each.word not in COBRA_BUILT_INS)


def command_of(executable: str, words: Sequence[str], description: str) -> Command:
    return Command(
        name=".".join(words),
        title=" ".join(words),
        description=description,
        parameters=NO_PARAMETERS,
        hints=NO_HINTS,
        action={"kind": "argv", "argv": [executable, *words]},
    )
