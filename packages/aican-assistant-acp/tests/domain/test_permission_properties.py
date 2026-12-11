from typing import Final

from aican_assistant_acp.domain.permission import (
    REJECTING,
    SHELL_OPERATORS,
    Accepted,
    Option,
    Request,
    Selected,
    accepted_command,
    answer,
    granted,
    speaks,
)
from hypothesis import given
from hypothesis import strategies as st

KINDS: Final = st.sampled_from(["allow_once", "allow_always", "reject_once", "reject_always"])
OPTIONS: Final = st.lists(
    st.builds(Option, option_id=st.text(min_size=1), kind=KINDS), unique_by=lambda option: option.option_id
).map(tuple)
REQUESTS: Final = st.builds(
    Request,
    title=st.text(),
    kind=st.sampled_from([None, "execute", "other", "read"]),
    command=st.none() | st.text(),
    options=OPTIONS,
    main=st.booleans(),
    background=st.booleans(),
    timeout=st.none() | st.floats(min_value=0.0, max_value=1000.0),
)
TOOL_NAMES: Final = st.text(alphabet="abcXYZ019_-", min_size=1)
ACCEPTED: Final = st.builds(
    Accepted,
    prefixes=st.lists(st.text()).map(tuple),
    commands=st.frozensets(st.text(min_size=1)),
    own=st.just("mcp__voice__"),
    after_a_stop=st.frozensets(TOOL_NAMES),
    speaking=st.frozensets(TOOL_NAMES),
    foreground_limit=st.floats(min_value=0.0, max_value=1000.0),
)


def kind_chosen(request: Request, outcome: object) -> str | None:
    chosen = [option.kind for option in request.options if outcome == Selected(option_id=option.option_id)]
    return chosen[0] if chosen else None


@given(command=st.text(), operator=st.sampled_from(sorted(SHELL_OPERATORS)), commands=st.frozensets(st.text()))
def test_a_command_holding_a_shell_operator_is_never_accepted(
    command: str, operator: str, commands: frozenset[str]
) -> None:
    assert not accepted_command(f"{command}{operator}", commands)


@given(request=REQUESTS, accepted=ACCEPTED)
def test_after_a_stop_nothing_but_a_tool_of_the_bridge_or_of_an_accepted_server_is_allowed_and_nothing_is_told(
    request: Request, accepted: Accepted
) -> None:
    decided = answer(request, accepted, stopped=True, unannounced=False)
    rejected = kind_chosen(request, decided.outcome) in {None, *REJECTING}
    spared = request.title.startswith(accepted.own) or (request.kind != "execute" and granted(request, accepted))
    assert (decided.refused, rejected or spared) == (None, True)


@given(request=REQUESTS, accepted=ACCEPTED)
def test_a_request_is_either_allowed_in_silence_or_refused_aloud(request: Request, accepted: Accepted) -> None:
    decided = answer(request, accepted, stopped=False, unannounced=False)
    refused = decided.refused is not None or decided.blocking
    assert (kind_chosen(request, decided.outcome) in {None, *REJECTING}) == refused


@given(pattern=st.text(), name=TOOL_NAMES)
def test_a_tool_titled_after_the_pattern_of_an_accepted_server_is_granted(pattern: str, name: str) -> None:
    request = Request(
        title=f"{pattern}{name}", kind=None, command=None, options=(), main=True, background=False, timeout=None
    )
    assert granted(
        request,
        Accepted(
            prefixes=(pattern,),
            commands=frozenset(),
            own="",
            after_a_stop=frozenset(),
            speaking=frozenset(),
            foreground_limit=0.0,
        ),
    )


@given(request=REQUESTS, accepted=ACCEPTED, stopped=st.booleans())
def test_a_request_handed_out_is_a_foreground_command_of_the_main_agent_beyond_the_limit(
    request: Request, accepted: Accepted, *, stopped: bool
) -> None:
    beyond = request.timeout is None or request.timeout > accepted.foreground_limit
    foreground = request.kind == "execute" and request.main and not request.background
    blocking = foreground and accepted.foreground_limit > 0 and beyond
    assert (not answer(request, accepted, stopped=stopped, unannounced=False).blocking) or (blocking and not stopped)


@given(request=REQUESTS, accepted=ACCEPTED, stopped=st.booleans())
def test_before_the_assistant_speaks_only_a_tool_of_the_bridge_that_speaks_is_allowed_and_nothing_is_told(
    request: Request, accepted: Accepted, *, stopped: bool
) -> None:
    decided = answer(request, accepted, stopped=stopped, unannounced=True)
    rejected = kind_chosen(request, decided.outcome) in {None, *REJECTING}
    assert (decided.refused, rejected or speaks(request.title, request.kind, accepted)) == (None, True)
