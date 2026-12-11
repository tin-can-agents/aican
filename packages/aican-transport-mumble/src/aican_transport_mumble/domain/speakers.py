from aican_transport.received import Speaker


def identified(certificate: str | None, session: int, name: str) -> Speaker:
    return Speaker(id=certificate or f"session {session}", name=name)


def removal(actor: int | None, reason: str, *, banned: bool) -> str:
    if actor is None:
        return ""
    return f", {'banned' if banned else 'kicked'} by session {actor}: {reason!r}"
