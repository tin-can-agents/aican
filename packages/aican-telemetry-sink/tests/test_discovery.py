from aican_kernel.discovery import Unknown
from aican_telemetry_sink.discovery import GROUP, telemetry_sink_adapter, telemetry_sink_names


def test_the_adapters_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.telemetry_sinks"


def test_a_name_no_package_registers_is_unknown() -> None:
    assert isinstance(telemetry_sink_adapter("no-such-adapter"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(telemetry_sink_names()) == sorted(telemetry_sink_names())
