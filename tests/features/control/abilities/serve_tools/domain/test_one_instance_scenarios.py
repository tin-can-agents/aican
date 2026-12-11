from pytest_bdd import given, parsers, scenarios, then, when

from aican.features.control.abilities.serve_tools.domain.one_instance import Presence, Step, next_step

scenarios("one_instance.feature")


@given("the tool does not run", target_fixture="presence")
def _absent() -> Presence:
    return Presence(name="the player", running=False, strays=())


@given("the tool runs", target_fixture="presence")
def _present() -> Presence:
    return Presence(name="the player", running=True, strays=())


@when(parsers.parse('it is launched with "{target}"'), target_fixture="step")
def _launched(presence: Presence, target: str) -> Step:
    return next_step(presence, (target,))


@when("it is launched without targets", target_fixture="step")
def _launched_alone(presence: Presence) -> Step:
    return next_step(presence, ())


@then("the tool is started")
def _started(step: Step) -> None:
    assert step is Step.LAUNCH


@then("the tool is left as it is")
def _left(step: Step) -> None:
    assert step is Step.LEAVE


@then("the tool is asked to open them")
def _opened(step: Step) -> None:
    assert step is Step.OPEN
