from dataclasses import dataclass
from enum import Enum


class Category(Enum):
    COULD_NOT_START = "could not start"
    STOPPED_WHILE_RUNNING = "stopped while running"
    RECOVERING = "in trouble but recovering"
    FATAL = "fatal"


@dataclass(frozen=True, slots=True, kw_only=True)
class Problem:
    category: Category
    message: str
    detail: str
