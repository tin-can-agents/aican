from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchedTo:
    transport: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AlreadyOn:
    transport: str


@dataclass(frozen=True, slots=True, kw_only=True)
class KeptOn:
    transport: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Disallowed:
    transport: str
    allowed: tuple[str, ...]


type TransportChoice = SwitchedTo | AlreadyOn | KeptOn | Disallowed
