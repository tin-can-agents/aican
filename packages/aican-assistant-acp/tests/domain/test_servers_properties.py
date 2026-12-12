from aican_assistant.ports import ToolServer
from aican_assistant_acp.domain.servers import Named, Shared, Unnamed, named, server_name, title_prefix
from hypothesis import given
from hypothesis import strategies as st

words = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=6)
separators = st.text(alphabet=" -_.,!…", min_size=1, max_size=3)
aliases = st.text(max_size=12)
plain = st.text(alphabet="abcdefghijklmnopqrstuvwxyz_-", max_size=8)


def server(name: str) -> ToolServer:
    return ToolServer(name=name, command="serve", args=())


def servers_of(aliases: tuple[str, ...]) -> tuple[ToolServer, ...]:
    return tuple(server(alias) for alias in aliases)


def names_of(result: tuple[Named, ...] | Unnamed | Shared) -> tuple[str, ...]:
    match result:
        case tuple():
            return tuple(each.name for each in result)
        case _:
            return ()


distinct_words = st.lists(words, unique=True, max_size=5).map(tuple)


@given(alias=aliases)
def test_a_name_is_either_empty_or_starts_with_the_prefix(alias: str) -> None:
    assert server_name(alias)[:5] in {"", "tool-"}


@given(parts=st.lists(words, min_size=1, max_size=4), separator=separators)
def test_the_words_of_an_alias_are_joined_by_dashes_whatever_separates_them(parts: list[str], separator: str) -> None:
    assert server_name(separator + separator.join(parts) + separator) == "tool-" + "-".join(parts)


@given(alias=st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789 ", max_size=12))
def test_a_name_ignores_the_case_of_the_alias(alias: str) -> None:
    assert server_name(alias.upper()) == server_name(alias)


@given(alias=separators)
def test_an_alias_without_letters_or_digits_gives_no_name(alias: str) -> None:
    assert server_name(alias) == ""


@given(aliases=distinct_words)
def test_servers_of_distinct_names_are_named_in_their_order(aliases: tuple[str, ...]) -> None:
    assert named(servers_of(aliases)) == tuple(Named(name="tool-" + alias, server=server(alias)) for alias in aliases)


@given(aliases=st.lists(aliases, max_size=6).map(tuple))
def test_no_two_named_servers_share_a_name(aliases: tuple[str, ...]) -> None:
    assert len(set(names_of(named(servers_of(aliases))))) == len(names_of(named(servers_of(aliases))))


@given(before=distinct_words, alias=words, after=distinct_words)
def test_the_first_tool_without_a_name_is_told(before: tuple[str, ...], alias: str, after: tuple[str, ...]) -> None:
    assert named(servers_of((*before, "…", *after, f"{alias}…!"))) == Unnamed(alias="…")


@given(alias=words, separator=separators)
def test_two_tools_that_share_a_name_are_told_in_their_order(alias: str, separator: str) -> None:
    assert named(servers_of((alias, separator + alias.upper(), alias + separator))) == Shared(
        first=alias, second=separator + alias.upper(), name="tool-" + alias
    )


@given(before=plain, after=plain, name=aliases)
def test_the_server_takes_the_place_of_its_mark_in_the_pattern(before: str, after: str, name: str) -> None:
    assert title_prefix(before + "{server}" + after, name) == before + name + after


@given(pattern=plain, name=aliases)
def test_a_pattern_without_the_mark_is_kept(pattern: str, name: str) -> None:
    assert title_prefix(pattern, name) == pattern
