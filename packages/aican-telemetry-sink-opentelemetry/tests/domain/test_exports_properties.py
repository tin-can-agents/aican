from aican_telemetry_sink_opentelemetry.domain.exports import EXPORTERS, OTLP_ENDPOINTS, exports_telemetry
from hypothesis import given
from hypothesis import strategies as st

VALUES = st.text(min_size=1)
OTHER_NAMES = st.text().filter(lambda name: name not in OTLP_ENDPOINTS + EXPORTERS)


@given(st.dictionaries(OTHER_NAMES, VALUES))
def test_no_other_variable_exports_anything(environ: dict[str, str]) -> None:
    assert not exports_telemetry(environ)


@given(st.dictionaries(st.sampled_from(OTLP_ENDPOINTS), VALUES, min_size=1))
def test_any_endpoint_exports(environ: dict[str, str]) -> None:
    assert exports_telemetry(environ)


@given(st.sampled_from(EXPORTERS), VALUES.filter(lambda value: value != "none"))
def test_any_exporter_but_none_exports(name: str, value: str) -> None:
    assert exports_telemetry({name: value})
