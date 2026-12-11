from aican_tool_description_openapi.domain.service import Operation, Secret, Service, arguments_of
from hypothesis import given
from hypothesis import strategies as st

SERVICES = st.builds(
    Service,
    description=st.text(),
    address=st.text(),
    operations=st.lists(st.builds(Operation, method=st.text(), path=st.text())).map(tuple[Operation, ...]),
    secret=st.none() | st.builds(Secret, scheme=st.text(), variable=st.text()),
)


@given(SERVICES)
def test_every_operation_declared_is_asked_of_the_server(service: Service) -> None:
    arguments = arguments_of(service)
    assert arguments.count("--operation") >= len(service.operations)
