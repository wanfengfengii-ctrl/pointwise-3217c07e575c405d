class BusinessError(Exception):
    def __init__(self, status: int, code: str, **details):
        super().__init__(code)
        self.status = status
        self.code = code
        self.details = details

    def payload(self) -> dict:
        return {"error": self.code, **self.details}


def object_fields(value, field: str, *names: str) -> dict:
    if not isinstance(value, dict):
        raise BusinessError(400, "invalid_input", field=field)
    expected = set(names)
    if value.keys() != expected:
        raise BusinessError(
            400, "invalid_fields", field=field,
            missing=sorted(expected - value.keys()),
            unexpected=sorted(str(key) for key in value.keys() - expected),
        )
    return value


def text(value, field: str, limit: int = 4000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise BusinessError(400, "invalid_input", field=field)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise BusinessError(400, "invalid_input", field=field) from exc
    return value


def identifier(value, field: str) -> str:
    value = text(value, field, 128)
    if value != value.strip() or not value.isprintable():
        raise BusinessError(400, "invalid_input", field=field)
    return value


def positive_integer(value, field: str) -> int:
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise BusinessError(400, "invalid_input", field=field)
    return value


def boolean(value, field: str) -> bool:
    if type(value) is not bool:
        raise BusinessError(400, "invalid_input", field=field)
    return value


def array(value, field: str, *, nonempty: bool = False) -> list:
    if not isinstance(value, list) or (nonempty and not value):
        raise BusinessError(400, "invalid_input", field=field)
    return value


def unique_identifiers(value, field: str, *, nonempty: bool = False) -> tuple[str, ...]:
    items = tuple(identifier(item, field) for item in array(value, field, nonempty=nonempty))
    if len(items) != len(set(items)):
        raise BusinessError(400, "duplicate_identifier", field=field)
    return items
