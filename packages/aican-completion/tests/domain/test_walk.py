from dataclasses import dataclass

from aican_completion.domain.walk import Entry, Walk, over, question, started, taken


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    word: str
    description: str


def entry(*words: str, description: str = "") -> Entry:
    return Entry(words=words, description=description)


def walk_of(pending: tuple[Entry, ...], entries: tuple[Entry, ...]) -> Walk:
    return Walk(pending=pending, entries=entries)


def test_a_walk_starts_with_the_commands_at_the_top_still_to_visit() -> None:
    assert started((Candidate(word="pr", description="Pull requests"), Candidate(word="api", description=""))) == (
        walk_of((entry("pr", description="Pull requests"), entry("api")), ())
    )


def test_the_next_command_is_asked_for_its_subcommands_above_the_depth() -> None:
    assert question(walk_of((entry("pr"), entry("api")), ()), 2) == ("pr",)


def test_a_command_at_the_depth_is_not_asked_for_its_subcommands() -> None:
    assert question(walk_of((entry("pr", "create"),), ()), 2) is None


def test_a_visited_command_is_kept_and_its_subcommands_come_before_the_rest() -> None:
    assert taken(walk_of((entry("pr"), entry("api")), ()), (Candidate(word="create", description="Create one"),)) == (
        walk_of((entry("pr", "create", description="Create one"), entry("api")), (entry("pr"),))
    )


def test_a_walk_with_nothing_left_to_visit_is_over() -> None:
    assert over(walk_of((), (entry("pr"),)), 100)


def test_a_walk_that_reached_its_largest_number_of_commands_is_over() -> None:
    assert over(walk_of((entry("api"),), (entry("pr"), entry("pr", "list"))), 2)


def test_a_walk_under_its_largest_number_with_commands_left_goes_on() -> None:
    assert not over(walk_of((entry("api"),), (entry("pr"),)), 2)
