from collections.abc import Callable, Mapping
from dataclasses import dataclass

type Environment = Mapping[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Launch:
    prefix: tuple[str, ...]
    variables: Callable[[Environment], Environment]


def no_variables(_environment: Environment, /) -> Environment:
    return {}
