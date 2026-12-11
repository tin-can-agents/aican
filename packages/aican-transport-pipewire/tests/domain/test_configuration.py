from aican_transport_pipewire.domain.configuration import SectionMissing, adapted


def test_the_properties_are_set_among_those_of_jack() -> None:
    assert adapted("jack.properties = {\n}\n", "aican-jack-1") == (
        "jack.properties = {\n    node.always-process = false\n    jack.default-as-system = true"
        "\n    node.group = aican-jack-1\n}\n"
    )


def test_only_the_first_section_is_adapted() -> None:
    assert adapted("jack.properties = {\n}\njack.properties = {\n}\n", "aican-jack-1") == (
        "jack.properties = {\n    node.always-process = false\n    jack.default-as-system = true"
        "\n    node.group = aican-jack-1\n}\n"
        "jack.properties = {\n}\n"
    )


def test_a_configuration_without_jack_properties_is_refused() -> None:
    assert adapted("context.properties = {\n}\n", "aican-jack-1") == SectionMissing(section="jack.properties = {")
