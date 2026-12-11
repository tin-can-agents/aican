from typing import TYPE_CHECKING, Final, cast

from aican_kernel.discovery import Unfit, Unknown
from aican_kernel.problems import Category, Problem
from aican_tool_description.discovery import tool_description_adapter, tool_description_names
from aican_tool_description.ports import Misdeclared

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from aican_tool_description.ports import Keys, ToolDescriptionAdapter

    type Described = Mapping[str, ToolDescriptionAdapter]

UNREAD: Final = "no installed source of the command sheets reads this key"


def described_by(sources: Iterable[str]) -> dict[str, ToolDescriptionAdapter]:
    names = dict.fromkeys((*sources, *tool_description_names()))
    found = {name: tool_description_adapter(name) for name in names}
    return {name: adapter for name, adapter in found.items() if not isinstance(adapter, Unknown | Unfit)}


def keys_of(adapter: ToolDescriptionAdapter) -> frozenset[str]:
    return frozenset(cast("Mapping[str, object]", adapter.tool_schema["properties"]))


def _read_by(adapter: ToolDescriptionAdapter, keys: Keys) -> Keys | Misdeclared:
    its = {key: value for key, value in keys.items() if key in keys_of(adapter)}
    return adapter.declared(its) if its else {}


def _unread(keys: Keys, adapters: Described) -> tuple[Problem, ...]:
    read = frozenset[str]().union(*map(keys_of, adapters.values()))
    return tuple(
        Problem(category=Category.COULD_NOT_START, message=UNREAD, detail=key) for key in sorted(keys.keys() - read)
    )


def problems_of_keys(keys: Keys, adapters: Described) -> tuple[Problem, ...]:
    answers = [_read_by(adapter, keys) for adapter in adapters.values()]
    misdeclared = [problem for each in answers if isinstance(each, Misdeclared) for problem in each.problems]
    return (*_unread(keys, adapters), *misdeclared)


def declared_keys(keys: Keys, adapters: Described) -> dict[str, object]:
    answers = [_read_by(adapter, keys) for adapter in adapters.values()]
    return {key: value for each in answers if not isinstance(each, Misdeclared) for key, value in each.items()}
