from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchedTo:
    transport: str


@dataclass(frozen=True, slots=True, kw_only=True)
class AlreadyOn:
    transport: str


@dataclass(frozen=True, slots=True, kw_only=True)
class KeptOn:
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Disallowed:
    reason: str


type TransportChoice = SwitchedTo | AlreadyOn | KeptOn | Disallowed
