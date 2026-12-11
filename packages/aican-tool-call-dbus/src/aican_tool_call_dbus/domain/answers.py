type Answer = bytes | bool | float | str | list[Answer] | tuple[Answer, ...] | dict[int | str, Answer] | None


def json_value(value: Answer) -> object:
    match value:
        case bytes():
            return list(value)
        case list() | tuple():
            return [json_value(each) for each in value]
        case dict():
            return {str(key): json_value(each) for key, each in value.items()}
        case _:
            return value
