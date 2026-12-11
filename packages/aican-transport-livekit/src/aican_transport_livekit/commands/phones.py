from typing import TYPE_CHECKING

import anyio
from aican_kernel.commands import Command, Done, Failed

from aican_transport_livekit.implementation.disk.phones import phones_file
from aican_transport_livekit.settings import phones_path

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_kernel.adapter import Section
    from aican_kernel.commands import Arguments


async def _run(sections: Mapping[str, Section], _arguments: Arguments, /) -> Done | Failed:
    try:
        paired = await anyio.to_thread.run_sync(phones_file(phones_path(sections)).load)
    except ValueError as error:
        return Failed(message=f"the paired phones cannot be read: {error}")
    return Done(lines=tuple(f"{phone.id}  {phone.name}" for phone in paired) or ("no phone is paired",))


phones = Command(name="phones", help="List the paired phones.", parameters=(), run=_run)
