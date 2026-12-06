import logging
import secrets
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_acknowledgement.settings import HANDED
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_acknowledgement_router.router import Router
from aican_acknowledgement_router.settings import Handed, RouterSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Sequence

    from aican_acknowledgement.ports import Acknowledgement, Bridge, Joinable
    from aican_kernel.adapter import Context, Schema, Section

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Joinable:
    draw: Callable[[Sequence[str]], str]
    handed: Handed

    @asynccontextmanager
    async def joined(self, bridge: Bridge, /) -> AsyncGenerator[Acknowledgement]:
        router = Router(draw=self.draw, sentences=self.handed.sentences)
        async with bridge.voices.following(router.prepare):
            logger.info("the router says the acknowledgements")
            yield router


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
            _ = RouterSettings.model_validate({key: value for key, value in section.items() if key not in HANDED})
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
        yield _Joinable(draw=self.draw, handed=Handed.model_validate(dict(section)))
