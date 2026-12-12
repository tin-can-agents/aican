import re
from collections.abc import Callable

import pytest

from aican.configuration.language import language_pack
from aican.configuration.settings import Language, UnderstandingSettings
from aican.entrypoints.speaking.text_stages import reply_stages
from aican.features.hearing.domain.approval import approves
from aican.features.hearing.domain.noise import Hallucinations, is_noise
from aican.features.speaking.abilities.acknowledge.domain.phrase import PhraseRefused, PhraseRules, checked
from aican.features.speaking.domain.text_stages import through
from aican.features.understanding.domain.meaning import Route, meaning_of

type RouteOf = Callable[[Language, str], str]


def said(*parts: str) -> str:
    return " ".join(parts)


def test_french_is_spoken_with_a_french_voice() -> None:
    assert language_pack("fr").voice == "fr_female"


def test_french_greets_in_french() -> None:
    assert "Je t'écoute." in language_pack("fr").greetings


def test_french_describes_the_end_of_session_tool_in_french() -> None:
    assert language_pack("fr").end_tool_description.startswith("Dire au revoir")


def test_french_tells_claude_that_the_board_gives_each_agents_latest_action() -> None:
    assert "dernière action" in language_pack("fr").board_tool_description


def test_french_knows_the_subtitle_credit_hallucination() -> None:
    assert "sous-titrage" in language_pack("fr").hallucination_prefixes


def route_sentences(name: str) -> tuple[str, ...]:
    return next(route.sentences for route in language_pack("fr").acknowledgements if route.name == name)


def stops_at(score: float) -> bool:
    routes = tuple(
        Route(
            name=route.name,
            threshold=UnderstandingSettings().threshold if route.threshold is None else route.threshold,
            least_words=0,
            least_confidence=None,
            stops=route.stops,
            answers=route.answers,
        )
        for route in language_pack("fr").acknowledgements
    )
    return meaning_of([score if route.stops else 0.0 for route in routes], routes).stops


@pytest.mark.parametrize(
    "score",
    [
        pytest.param(0.962, id="Stop !"),
        pytest.param(0.963, id="stop"),
        pytest.param(0.970, id="Non, stop."),
        pytest.param(0.979, id="Stop, stop."),
    ],
)
def test_a_short_stop_of_the_log_stops_in_french(score: float) -> None:
    assert stops_at(score)


@pytest.mark.parametrize(
    "score",
    [
        pytest.param(0.912, id="Arrête le vecteur !"),
        pytest.param(0.876, id="Arrête le Richter !"),
        pytest.param(0.859, id="Ah, mais attendons."),
        pytest.param(0.857, id="que tu vas faire."),
        pytest.param(0.847, id="que bah t'arrêtes"),
        pytest.param(0.800, id="Un moment !"),
        pytest.param(0.767, id="Qu'est-ce que tu es en train de faire ?"),
    ],
)
def test_words_of_the_log_wrongly_taken_for_a_stop_do_not_stop_in_french(score: float) -> None:
    assert not stops_at(score)


def test_french_stops_only_on_a_closer_match_than_any_other_route_asks() -> None:
    thresholds = {route.name: route.threshold or 0.0 for route in language_pack("fr").acknowledgements}
    assert max(thresholds, key=lambda name: thresholds[name]) == "stop"


def test_french_acknowledges_a_stop_without_naming_what_it_stops() -> None:
    assert not [sentence for sentence in route_sentences("stop") if re.search(r"tout\.|travail", sentence)]


def test_french_answers_whether_it_hears_by_saying_yes() -> None:
    assert "Oui, je t'entends." in route_sentences("presence")


def test_french_knows_the_thanks_for_watching_hallucination() -> None:
    pack = language_pack("fr")
    hallucinations = Hallucinations(texts=pack.hallucinations, prefixes=pack.hallucination_prefixes)
    assert is_noise("Merci d'avoir regardé cette vidéo !", hallucinations)


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Stop, est-ce que tu peux arrêter ?", "stop"),
        ("C'est parti.", "go_ahead"),
        ("Lance-toi.", "go_ahead"),
        ("Oui, fais-le.", "go_ahead"),
        ("Oui, c'est bien.", "yes"),
        ("Je garde.", "yes"),
        ("Arrête !", "stop"),
        ("Stop !", "stop"),
        ("stop", "stop"),
        ("Non, stop.", "stop"),
        ("Yeah, stop.", "stop"),
        ("Est-ce que tu m'entends ?", "presence"),
        ("Tu es là ?", "presence"),
        ("Est-ce que tu peux regarder ce qui reste à faire sur 10-44 ?", "question"),
        ("Il y a un truc qui coupe.", "problem"),
        ("Tu es...", "unfinished"),
        ("Bon travail.", "compliment"),
        ("Bravo, tu as bien travaillé.", "compliment"),
        ("Super boulot.", "compliment"),
        ("Merci beaucoup.", "thanks"),
        ("Ok, on va mettre fin à la conversation.", "end"),
        ("Là, j'ai redémarré le pont.", "presence"),
        ("Ça y est, j'ai redémarré.", "presence"),
        ("Tu m'entends ?", "presence"),
        ("J'ai une idée…", "idea_coming"),
        ("Je pensais à un truc.", "idea_coming"),
        ("On pourrait utiliser un autre outil.", "idea"),
        ("On s'arrête là.", "end"),
        ("On s'arrête là pour le moment.", "end"),
        ("Merci pour le coup de main.", "thanks"),
        ("Tu as fait du bon boulot.", "compliment"),
        ("Il me vient une idée.", "idea_coming"),
        ("Vas-y, tu peux lancer.", "go_ahead"),
        ("Oui, ça me convient.", "yes"),
        ("Est-ce que tu peux lire le Wikipédia sur la Savoie ?", "request"),
        ("Et donc, qu'est-ce que c'est la suite ?", "question"),
        ("Non.", "no"),
        ("C'est exactement ça.", "yes"),
        ("On peut lancer ça maintenant.", "go_ahead"),
        (
            "Oui, c'est plus clair. Si c'est faisable dans un temps raisonnable, on peut lancer ça maintenant.",
            "go_ahead",
        ),
        (
            said(
                "Ouais ça me va, prépare ça maintenant et on verra ça demain quand je cours, quand j'irai courir.",
                "Mais tu peux déjà préparer ça maintenant et on l'activera quand on redémarrera le pont.",
            ),
            "go_ahead",
        ),
        ("Pardon, tu peux me le redire encore une fois ?", "explain"),
        ("Je ne vois pas ce que tu veux dire, tu peux m'expliquer ?", "explain"),
        ("Ce fichier-là, tu le laisses tel qu'il est.", "leave_it"),
    ],
)
def test_french_words_take_the_route_of_their_meaning(
    words: str, expected: str, route_of: Callable[[Language, str], str]
) -> None:
    assert route_of("fr", words) == expected


@pytest.mark.integration
@pytest.mark.parametrize(
    "words",
    [
        "Mais sans que ce soit nécessairement stop.",
        "J'ai pas dit stop parce que t'es allé super vite, donc il n'y avait rien à stopper.",
        "Oui, ça s'est bien arrêté.",
        "Est-ce que tu as eu le temps de lire l'article sur la Savoie ou tu t'es arrêté avant ?",
        "Ok on commence par le stop",
        "Allez, c'est parti.",
        "Vas-y, lance.",
        "On laisse comme ça.",
        "On laisse.",
        "On s'arrête là.",
        "Non, on laisse ça comme ça.",
        "Ne touche pas à ce fichier.",
        "Arrête le vecteur !",
        "Arrête le Richter !",
        "Ah, mais attendons.",
        "que tu vas faire.",
        "que bah t'arrêtes",
        "Un moment !",
        "Qu'est-ce que tu es en train de faire ?",
    ],
)
def test_french_words_about_stopping_do_not_stop(words: str, route_of: RouteOf) -> None:
    assert route_of("fr", words) != "stop"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Bon, on laisse ça de côté, arrête de chercher.", "neutral"),
        ("Hé, tu peux t'arrêter là ?", "neutral_question"),
    ],
)
def test_french_a_longer_request_to_stop_reaches_the_agent_with_the_neutral_acknowledgement(
    words: str, expected: str, route_of: RouteOf
) -> None:
    assert route_of("fr", words) == expected


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("Arrête, Velsi.", "neutral"),
        ("Arrête VLC.", "neutral"),
        ("Tu peux l'arrêter, c'est bon.", "neutral"),
    ],
)
def test_french_a_request_to_stop_one_of_the_users_tools_takes_the_route_of_its_words(
    words: str, expected: str, route_of: RouteOf
) -> None:
    assert route_of("fr", words) == expected


@pytest.mark.integration
@pytest.mark.parametrize(
    "words",
    [
        said(
            "C'est dommage que dans les moments longs comme ça,",
            "tu ne puisses pas me dire ce qui est en train de se passer.",
        ),
        said(
            "Tu ne m'as peut-être pas entendu parce qu'il y a eu encore un problème avec Mumble.",
            "Mais je voulais dire que j'ai validé dans mes notes les réponses de validation.",
        ),
        said(
            "Non, je cherche vraiment à accélérer, fluidifier la conversation. Tu m'as parlé des 1,2 secondes.",
            "Je veux en savoir plus sur pourquoi on a mis ça en place, à quoi ça sert.",
        ),
        said(
            "Ah oui, je voulais te dire que dans mes notes aussi,",
            "j'ai relu valider, trier, filtrer, ajouter les éléments du...",
        ),
    ],
)
def test_french_words_close_to_no_route_get_the_neutral_acknowledgement(words: str, route_of: RouteOf) -> None:
    assert route_of("fr", words) == "neutral"


@pytest.mark.integration
@pytest.mark.parametrize(
    "words",
    [
        "Les nouveaux seuils sont-ils activés ?",
        "Est-ce que les voix sont synthétisées plus rapidement qu'elles ne prennent de temps à prononcer ?",
        said(
            "Sur le ticket de 44 qui parlait de la fluidification de la parole,",
            "il resterait quoi à faire qu'on n'a pas encore abordé ?",
        ),
    ],
)
def test_french_questions_close_to_no_route_get_the_neutral_acknowledgement_for_a_question(
    words: str, route_of: RouteOf
) -> None:
    assert route_of("fr", words) == "neutral_question"


@pytest.mark.parametrize("sentence", ["Ah, OK.", "Je vois."])
def test_the_french_neutral_acknowledgement_does_not_react_to_news(sentence: str) -> None:
    assert sentence not in language_pack("fr").neutral_acknowledgements


def test_french_announces_two_tasks_in_progress_in_french() -> None:
    assert language_pack("fr").announcements.at_work[0] == "Deux tâches en cours."


def test_french_announces_ten_tasks_in_progress_in_french() -> None:
    assert language_pack("fr").announcements.at_work[-1] == "Dix tâches en cours."


def test_french_announces_more_than_ten_tasks_in_progress_in_french() -> None:
    assert language_pack("fr").announcements.many_at_work == "Plus de dix tâches en cours."


def test_french_warns_that_the_voice_is_lost_in_french() -> None:
    assert language_pack("fr").voice_lost.startswith("Je n'ai plus de voix")


def test_french_says_that_the_speech_synthesizer_is_starting_in_french() -> None:
    assert language_pack("fr").voice_starting == "Lancement du synthétiseur vocal en cours."


def test_french_says_that_it_is_ready_to_start_in_french() -> None:
    assert language_pack("fr").voice_ready == "Prêt à démarrer."


def test_french_says_that_claude_code_does_not_answer_in_french() -> None:
    assert language_pack("fr").unanswered.startswith("Claude ne répond pas")


def test_french_describes_the_board_tool_in_french() -> None:
    assert language_pack("fr").board_tool_description.startswith("Lire le tableau des agents")


def test_french_describes_the_play_tool_in_french() -> None:
    assert language_pack("fr").play_tool_description.startswith("Faire écouter un fichier audio")


@pytest.mark.parametrize("words", ["Oui.", "Ouais, ouais.", "Hm.", "Mmh.", "D'accord.", "Ah oui !", "OK.", "C'est ça."])
def test_french_words_of_approval_approve(words: str) -> None:
    assert approves(words, language_pack("fr").approvals)


@pytest.mark.parametrize("words", ["Non.", "Attends.", "Ou alors…", "Stop.", "Oui, mais non.", "Vas-y."])
def test_french_words_that_say_more_do_not_approve(words: str) -> None:
    assert not approves(words, language_pack("fr").approvals)


def test_french_asks_whether_to_end_the_session_in_french() -> None:
    assert language_pack("fr").ending.question.startswith("Je ferme la session ?")


@pytest.mark.parametrize("words", ["Oui.", "Oui, oui.", "Ouais.", "Oui, vas-y.", "Je confirme.", "Oui, ferme."])
def test_a_french_yes_confirms_the_end_of_the_session(words: str) -> None:
    assert approves(words, language_pack("fr").ending.yes)


@pytest.mark.parametrize("words", ["Hm.", "Non.", "Attends.", "Bye.", "Merci.", "Oui, mais attends."])
def test_french_words_other_than_a_yes_do_not_confirm_the_end_of_the_session(words: str) -> None:
    assert not approves(words, language_pack("fr").ending.yes)


def french_phrase(phrase: str) -> str | PhraseRefused:
    phrasing = language_pack("fr").phrasing
    assert phrasing is not None
    return checked(phrase, PhraseRules(forbidden=phrasing.forbidden), last=None)


@pytest.mark.parametrize(
    "phrase",
    [
        "Oui, je t'entends bien.",
        "Super, je t'écoute.",
        "Parfait, je te suis.",
        "Je t\N{RIGHT SINGLE QUOTATION MARK}écoute, continue.",
        "J'ai bien compris.",
        "C'est noté.",
        "Bien reçu.",
        "D'accord, vas-y.",
        "Pas de souci, je reste là.",
        "Je m'en occupe.",
        "Bien reçu, je regarde ça.",
        "Je n'ai pas dit ça, désolé.",
        "Pardon, je ralentis.",
        "Bien compris, je garde celle-ci.",
        "Très bien, j'ai saisi ta question sur la configuration du pont.",
    ],
)
def test_french_says_a_written_acknowledgement_in_the_first_person_or_with_an_apology_whatever_its_length(
    phrase: str,
) -> None:
    assert french_phrase(phrase) == phrase


@pytest.mark.parametrize(
    "phrase",
    [
        "Bien reçu, je transmets.",
        "D'accord, j'arrête.",
        "C'est noté, on part sur le 44 !",
        "Compris, je vérifie tout de suite.",
        "À bientôt !",
        "Je suis ton assistant.",
        "OK, compris.",
        "Stop, compris.",
    ],
)
def test_french_refuses_a_written_acknowledgement_that_promises_stops_or_speaks_of_itself(phrase: str) -> None:
    assert isinstance(french_phrase(phrase), PhraseRefused)


def test_french_tells_the_model_to_promise_nothing() -> None:
    phrasing = language_pack("fr").phrasing
    assert phrasing is not None
    assert "ne promets aucune action" in phrasing.prompt


def test_french_asks_the_model_for_a_short_sentence_without_a_hard_limit() -> None:
    phrasing = language_pack("fr").phrasing
    assert phrasing is not None
    assert "une phrase courte, une dizaine de mots au plus en général" in phrasing.prompt


@pytest.mark.parametrize("words", ["flou", "je regarde", "je m'en occupe", "je vérifie", "un à cinq mots"])
def test_french_gives_the_model_no_words_to_copy(words: str) -> None:
    phrasing = language_pack("fr").phrasing
    assert phrasing is not None
    assert words not in phrasing.prompt


@pytest.mark.integration
def test_french_asking_whether_the_assistant_still_works_is_never_closed_by_the_acknowledgement(
    route_of: RouteOf,
) -> None:
    answered = {route.name for route in language_pack("fr").acknowledgements if route.answers}
    assert route_of("fr", "Tu es encore en train de travailler ou j'attends pour rien ?") not in answered


def test_french_pauses_and_resumes_the_listening_with_the_phrases_decided() -> None:
    listening = language_pack("fr").listening
    assert ("pause d'écoute" in listening.pause, "reprends l'écoute" in listening.resume) == (True, True)


def test_french_drops_the_opening_acknowledgement_of_a_reply() -> None:
    assert (
        through(reply_stages(language_pack("fr")), "Tu as raison, mais je ne suis pas d'accord.").text
        == "Je ne suis pas d'accord."
    )
