from collections.abc import Callable

import pytest

from aican.configuration.language import language_pack
from aican.configuration.settings import Language
from aican.entrypoints.speaking.text_stages import reply_stages
from aican.features.speaking.domain.text_stages import through

type RouteOf = Callable[[Language, str], str]


def test_german_is_spoken_with_a_german_voice() -> None:
    assert language_pack("de").voice == "de_female"


def test_german_greets_in_german() -> None:
    assert "Ich höre zu." in language_pack("de").greetings


def test_german_knows_the_subtitle_credit_hallucination() -> None:
    assert "untertitel im auftrag" in language_pack("de").hallucination_prefixes


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Stopp, kannst du bitte sofort aufhören?", "stop"),
        ("Hörst du mich überhaupt?", "presence"),
        ("Vielen Dank, das war super.", "thanks"),
        ("Bis morgen, gute Nacht.", "end"),
        ("Kannst du die Tests laufen lassen?", "request"),
        ("Ja, genau so machen wir das.", "go_ahead"),
        ("Du hast richtig gute Arbeit geleistet.", "compliment"),
        ("Ja, das passt so.", "yes"),
        ("Ja, mach das.", "go_ahead"),
        ("Mir ist gerade eine Idee gekommen…", "idea_coming"),
        ("Vielen Dank dafür.", "thanks"),
        ("Ich habe die App neu gestartet.", "presence"),
        ("Wir hören für heute hier auf.", "end"),
        ("Du hast echt super Arbeit gemacht.", "compliment"),
        ("Danke für die Hilfe.", "thanks"),
        ("Na los, du kannst es starten.", "go_ahead"),
        ("Ja, so passt das für mich.", "yes"),
        ("Warte, mir ist gerade etwas eingefallen.", "idea_coming"),
        ("Wir könnten ein anderes Werkzeug nehmen.", "idea"),
        ("So, ich habe neu gestartet.", "presence"),
        ("Wir hören hier fürs Erste auf.", "end"),
        ("Komm, lass gut sein, hör auf zu suchen.", "stop"),
        ("Hey, kannst du da aufhören?", "stop"),
        ("Hör auf!", "stop"),
        ("Nein.", "no"),
        ("Also, was kommt als Nächstes?", "question"),
        ("Entschuldige, kannst du das noch einmal sagen?", "explain"),
        ("Ich verstehe das nicht, kannst du es mir erklären?", "explain"),
        ("Lass die Datei bitte so, wie sie ist.", "leave_it"),
    ],
)
def test_german_words_take_the_route_of_their_meaning(words: str, expected: str, route_of: RouteOf) -> None:
    assert route_of("de", words) == expected


@pytest.mark.integration
@pytest.mark.parametrize(
    "words",
    [
        "Hast du gesehen, ob es richtig gestoppt hat?",
        "Los, wir fangen an.",
        "Lassen wir das so.",
        "Ich habe nicht stopp gesagt, du warst nur zu schnell.",
        "Ja, es hat richtig aufgehört.",
        "Hattest du Zeit, den Artikel fertig zu lesen, oder hast du vorher aufgehört?",
        "Okay, wir fangen mit dem Stopp an.",
        "Lass es so, das ist gut.",
        "Wir hören hier auf.",
        "Nein, wir lassen es so.",
        "Fass diese Datei nicht an.",
    ],
)
def test_german_words_about_stopping_do_not_stop(words: str, route_of: RouteOf) -> None:
    assert route_of("de", words) != "stop"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Stopp VLC.", "neutral"),
        ("Du kannst es stoppen, ist gut.", "stop"),
    ],
)
def test_german_a_request_to_stop_one_of_the_users_tools_takes_the_route_of_its_words(
    words: str, expected: str, route_of: RouteOf
) -> None:
    assert route_of("de", words) == expected


@pytest.mark.integration
def test_german_asking_whether_the_assistant_still_works_is_never_closed_by_the_acknowledgement(
    route_of: RouteOf,
) -> None:
    answered = {route.name for route in language_pack("de").acknowledgements if route.answers}
    assert route_of("de", "Arbeitest du noch oder warte ich umsonst?") not in answered


def test_german_drops_the_opening_acknowledgement_of_a_reply() -> None:
    assert (
        through(reply_stages(language_pack("de")), "Alles klar, ich starte die Tests.").text == "Ich starte die Tests."
    )
