from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Resume:
    session_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Load:
    session_id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Fresh:
    pass


type Reopening = Resume | Load | Fresh


def reopening(saved: str | None, *, resumes: bool, loads: bool) -> Reopening:
    if not saved:
        return Fresh()
    if resumes:
        return Resume(session_id=saved)
    if loads:
        return Load(session_id=saved)
    return Fresh()
