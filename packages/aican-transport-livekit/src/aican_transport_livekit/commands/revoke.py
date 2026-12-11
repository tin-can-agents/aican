from typing import TYPE_CHECKING, assert_never, cast

import anyio
from aican_kernel.commands import Command, Done, Failed, Kind, Parameter

from aican_transport_livekit.domain.phones import NotPaired, Revoked, revoked
from aican_transport_livekit.implementation.disk.phones import PhonesFile, phones_file
from aican_transport_livekit.settings import phones_path

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_kernel.adapter import Section
    from aican_kernel.commands import Arguments


def _revoke(file: PhonesFile, ids: tuple[str, ...]) -> Done | Failed:
    outcome = revoked(file.load(), ids)
    match outcome:
        case NotPaired(ids=unknown):
            return Failed(message=f"no phone is paired as {', '.join(unknown)}: nothing is revoked")
        case Revoked(kept=kept, gone=gone):
            file.save(kept)
            return Done(
                lines=(
                    *(f"revoked {phone.id}  {phone.name}" for phone in gone),
                    "a call under way goes on with its key: restart the bridge to end it",
                )
            )
        case _:
            assert_never(outcome)


async def _run(sections: Mapping[str, Section], arguments: Arguments, /) -> Done | Failed:
    ids = cast("tuple[str, ...]", arguments["phones"])
    try:
        return await anyio.to_thread.run_sync(_revoke, phones_file(phones_path(sections)), ids)
    except ValueError as error:
        return Failed(message=f"the paired phones cannot be read: {error}")


revoke = Command(
    name="revoke",
    help="Revoke paired phones: the next call gives them no key.",
    parameters=(
        Parameter(
            name="phones",
            help="The identifiers of the phones, as the phones command lists them.",
            kind=Kind.TEXT,
            positional=True,
            many=True,
            required=True,
        ),
    ),
    run=_run,
)
