from typing import TYPE_CHECKING, ClassVar

from aican_acknowledgement.settings import HANDED
from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Mapping


class RouterSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        json_schema_extra={
            "description": (
                "The acknowledgement said from the sentences of the language, chosen by the routes of their meaning "
                "(ADR-010)."
            )
        },
    )


class Handed(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="ignore")

    sentences: dict[str, list[str]]


def own(section: Mapping[str, object]) -> dict[str, object]:
    return {key: value for key, value in section.items() if key not in HANDED}
