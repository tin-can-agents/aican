from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Operation:
    method: str
    path: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Secret:
    scheme: str
    variable: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Service:
    description: str
    address: str
    operations: tuple[Operation, ...]
    secret: Secret | None


def said(operation: Operation) -> str:
    return f"{operation.method} {operation.path}"


def arguments_of(service: Service) -> tuple[str, ...]:
    operations = (word for each in service.operations for word in ("--operation", said(each)))
    secret = (
        () if service.secret is None else ("--scheme", service.secret.scheme, "--variable", service.secret.variable)
    )
    return ("--description", service.description, "--address", service.address, *operations, *secret)


def variables_of(service: Service) -> tuple[str, ...]:
    return () if service.secret is None else (service.secret.variable,)


def presented(service: Service) -> str:
    operations = ", ".join(map(said, service.operations))
    told = f"the web service {service.address}, described by {service.description}, to call only {operations}"
    return told if service.secret is None else f"{told}, with the secret of {service.secret.variable}"
