from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast, override

import anyio
from aican_encoder.ports import Encoder, EncoderAdapter
from aican_kernel.discovery import deferred
from aican_kernel.problems import Category, Problem
from pydantic import ValidationError

from aican_encoder_onnx.settings import OnnxSettings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context, Schema, Section

ENGINE: Final = "aican_encoder_onnx.engine:loaded"


class OnnxEncoderAdapter(EncoderAdapter):
    @property
    @override
    def schema(self) -> Schema:
        return OnnxSettings.model_json_schema()

    @override
    def available(self) -> bool:
        return True

    @override
    def problems(self, section: Section, /) -> list[Problem]:
        try:
            _ = OnnxSettings.model_validate(dict(section))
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

    @override
    @asynccontextmanager
    async def opened(self, section: Section, _context: Context, /) -> AsyncGenerator[Encoder]:
        settings = OnnxSettings.model_validate(dict(section))
        loaded = cast("Callable[[str, str, str, str], Encoder]", await anyio.to_thread.run_sync(deferred, ENGINE))
        yield await anyio.to_thread.run_sync(
            loaded, settings.model, settings.file, settings.tokenizer, settings.revision
        )
