import secrets
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_acknowledgement_router.implementation.routing.joinable import JoinableRouter
from aican_acknowledgement_router.settings import Handed, RouterSettings, own

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Sequence

    from aican_acknowledgement.ports import Joinable
    from aican_kernel.adapter import Context, Schema, Section


@dataclass(frozen=True, slots=True, kw_only=True)
class RouterAcknowledgementAdapter:
    draw: Callable[[Sequence[str]], str] = secrets.choice

    @property
    def schema(self) -> Schema:
        return RouterSettings.model_json_schema()

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = RouterSettings.model_validate(own(section))
        except ValidationError as error:
            return [
                Problem(
                    category=Category.COULD_NOT_START,
                    message=detail["msg"],
                    detail=".".join(str(part) for part in detail["loc"]),
                )
                for detail in error.errors(include_url=False, include_input=False, include_context=False)
            ]
        return []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Joinable]:
        del context
        yield JoinableRouter(draw=self.draw, sentences=Handed.model_validate(dict(section)).sentences)
