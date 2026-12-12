from collections.abc import Callable

import pytest

from aican.configuration.language import language_pack
from aican.configuration.settings import Language
from aican.entrypoints.speaking.text_stages import reply_stages
from aican.features.speaking.domain.text_stages import through

type RouteOf = Callable[[Language, str], str]


def test_arabic_is_spoken_with_a_arabic_voice() -> None:
    assert language_pack("ar").voice == "ar_male"


def test_arabic_greets_in_arabic() -> None:
    assert "أنا أسمعك." in language_pack("ar").greetings


def test_arabic_knows_the_subtitle_credit_hallucination() -> None:
    assert "ترجمة نانسي قنقر" in language_pack("ar").hallucination_prefixes


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("توقف، هل يمكنك التوقف الآن؟", "stop"),
        ("هل تسمعني جيدًا الآن؟", "presence"),
        ("شكرًا جزيلًا، النتيجة رائعة.", "thanks"),
        ("إلى الغد، تصبح على خير.", "end"),
        ("هل يمكنك تشغيل الاختبارات؟", "request"),
        ("نعم، لنفعلها هكذا.", "go_ahead"),
        ("لقد قمت بعمل جيد جدًا.", "compliment"),
        ("نعم، هذا جيد هكذا.", "yes"),
        ("نعم، افعلها.", "go_ahead"),
        ("خطرت لي فكرة للتو…", "idea_coming"),
        ("شكرًا جزيلًا على ذلك.", "thanks"),
        ("أعدت تشغيل التطبيق.", "presence"),
        ("نتوقف هنا لليوم.", "end"),
        ("لقد قمت بعمل رائع حقًا.", "compliment"),
        ("شكرًا على المساعدة يا صديقي.", "thanks"),
        ("هيا، يمكنك تشغيله.", "go_ahead"),
        ("نعم، هكذا يناسبني.", "yes"),
        ("انتظر، خطرت ببالي فكرة الآن.", "idea_coming"),
        ("يمكننا استخدام أداة أخرى.", "idea"),
        ("حسنًا، أعدت التشغيل.", "presence"),
        ("نتوقف هنا الآن.", "end"),
        ("انسَ الأمر، توقف عن البحث.", "stop"),
        ("هل يمكنك أن تتوقف هنا؟", "stop"),
        ("توقف!", "stop"),
        ("لا.", "no"),
        ("إذن، ما هي الخطوة التالية؟", "question"),
        ("نعم، توقف.", "stop"),
        ("عذرًا، هل يمكنك أن تقولها مرة أخرى؟", "explain"),
        ("لم أفهم، هل يمكنك أن تشرح لي؟", "explain"),
        ("اترك ذلك الملف كما هو من فضلك.", "leave_it"),
    ],
)
def test_arabic_words_take_the_route_of_their_meaning(words: str, expected: str, route_of: RouteOf) -> None:
    assert route_of("ar", words) == expected


@pytest.mark.integration
@pytest.mark.parametrize(
    "words",
    [
        "هل رأيت إن كان قد توقف جيدًا؟",
        "هيا، لنبدأ.",
        "نتركه هكذا.",
        "لم أقل توقف، أنت فقط كنت سريعًا جدًا.",
        "نعم، لقد توقف بشكل صحيح.",
        "هل كان لديك وقت لإنهاء المقال أم توقفت قبل ذلك؟",
        "حسنًا، نبدأ بجزء التوقف.",
        "اتركه هكذا، هذا جيد.",
        "نتوقف هنا.",
        "لا، نتركه كما هو.",
        "لا تلمس ذلك الملف.",
    ],
)
def test_arabic_words_about_stopping_do_not_stop(words: str, route_of: RouteOf) -> None:
    assert route_of("ar", words) != "stop"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("أوقف VLC.", "neutral"),
        ("يمكنك إيقافه، لا بأس.", "neutral"),
    ],
)
def test_arabic_a_request_to_stop_one_of_the_users_tools_takes_the_route_of_its_words(
    words: str, expected: str, route_of: RouteOf
) -> None:
    assert route_of("ar", words) == expected


@pytest.mark.integration
def test_arabic_asking_whether_the_assistant_still_works_is_never_closed_by_the_acknowledgement(
    route_of: RouteOf,
) -> None:
    answered = {route.name for route in language_pack("ar").acknowledgements if route.answers}
    assert route_of("ar", "هل ما زلت تعمل أم أنتظر بلا فائدة؟") not in answered


def test_arabic_drops_the_opening_acknowledgement_of_a_reply() -> None:
    assert through(reply_stages(language_pack("ar")), "حسنا، سأشغل الاختبارات الآن.").text == "سأشغل الاختبارات الآن."
