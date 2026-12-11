from aican_recording.ports import Stream


def kept_streams(*, heard: bool, played: bool) -> frozenset[Stream]:
    chosen = ((Stream.HEARD, heard), (Stream.PLAYED, played))
    return frozenset(stream for stream, kept in chosen if kept)


def described(streams: frozenset[Stream]) -> str:
    return ", ".join(sorted(stream.value for stream in streams)) or "nothing"
