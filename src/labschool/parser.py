import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from .errors import FormatError, SchemaError, UnsupportedVersionError
from .models import AIDeclaration, Assignment, Submission


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FormatError(f"Повторяющийся ключ JSON: {key}")
        result[key] = value
    return result


def _constant(value: str) -> None:
    raise FormatError(f"Недопустимая константа JSON: {value}")


def decode_json(raw: str | bytes) -> object:
    try:
        return json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise FormatError(f"Повреждённый JSON: {exc}") from exc


def _object(value: object, fields: set[str], path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise SchemaError(path, "Ожидается JSON-объект")
    if not all(isinstance(k, str) for k in value):
        raise SchemaError(path, "Имена полей должны быть строками")
    extra = set(value) - fields
    if extra:
        key = sorted(extra)[0]
        raise SchemaError(key if path == "$" else f"{path}.{key}", "Неизвестное поле")
    missing = fields - set(value)
    if missing:
        key = sorted(missing)[0]
        raise SchemaError(
            key if path == "$" else f"{path}.{key}", "Обязательное поле отсутствует"
        )
    return value


def _string(value: object, field: str, *, nonempty: bool = False) -> str:
    if not isinstance(value, str):
        raise SchemaError(field, "Ожидается строка")

    try:
        value.encode("utf-8")
    except UnicodeError as exc:
        raise SchemaError(field, "Недопустимый символ Unicode") from exc
    if nonempty and not value.strip():
        raise SchemaError(field, "Строка не должна быть пустой")
    return value


def parse_submission(raw: object) -> Submission:
    value = decode_json(raw) if isinstance(raw, (str, bytes)) else raw
    data = _object(
        value,
        {
            "submission_id",
            "student_id",
            "assignment_id",
            "submitted_at",
            "text",
            "code",
            "ai_declaration",
            "schema_version",
            "template_id",
        },
        "$",
    )
    identifiers = {
        key: _string(data[key], key, nonempty=True)
        for key in ("submission_id", "student_id", "assignment_id")
    }
    stamp = _string(data["submitted_at"], "submitted_at")
    if type(data["schema_version"]) is not int:
        raise SchemaError("schema_version", "Версия должна быть целым числом")
    if data["schema_version"] != 1:
        raise UnsupportedVersionError()
    try:
        if datetime.fromisoformat(stamp).utcoffset() is None:
            raise ValueError
    except ValueError as exc:
        raise SchemaError("submitted_at", "Нужны дата и время ISO с зоной") from exc

    def optional(value: object, key: str) -> str | None:
        return None if value is None else _string(value, key, nonempty=True)

    ai = _object(
        data["ai_declaration"],
        {"used", "verified_by_student", "tool", "purpose"},
        "ai_declaration",
    )
    for key in ("used", "verified_by_student"):
        if type(ai[key]) is not bool:
            raise SchemaError("ai_declaration." + key, "Ожидается bool")
    tool = optional(ai["tool"], "ai_declaration.tool")
    purpose = optional(ai["purpose"], "ai_declaration.purpose")
    if ai["used"] and not (tool and purpose):
        raise SchemaError("ai_declaration", "Укажите инструмент и цель")
    text, code = _string(data["text"], "text"), _string(data["code"], "code")
    if not text.strip() and not code.strip():
        raise SchemaError("text/code", "Заполните текст или код")
    return Submission(
        **identifiers,
        submitted_at=stamp,
        schema_version=1,
        template_id=optional(data["template_id"], "template_id"),
        text=text,
        code=code,
        ai_declaration=AIDeclaration(
            ai["used"], tool, purpose, ai["verified_by_student"]
        ),
    )


def parse_assignments(raw: object) -> dict[str, Assignment]:
    value = decode_json(raw) if isinstance(raw, (str, bytes)) else raw
    if not isinstance(value, list):
        raise SchemaError("assignments", "Ожидается массив заданий")
    result: dict[str, Assignment] = {}
    for index, item in enumerate(value):
        path = f"assignments[{index}]"
        data = _object(
            item,
            {
                "assignment_id",
                "title",
                "requirements",
                "template_text",
                "template_code",
            },
            path,
        )
        assignment_id = _string(
            data["assignment_id"], f"{path}.assignment_id", nonempty=True
        )
        if assignment_id in result:
            raise SchemaError(
                f"{path}.assignment_id", "Повторяющийся идентификатор задания"
            )
        requirements = data["requirements"]
        if not isinstance(requirements, list):
            raise SchemaError(f"{path}.requirements", "Ожидается массив строк")
        result[assignment_id] = Assignment(
            assignment_id,
            _string(data["title"], f"{path}.title", nonempty=True),
            tuple(
                _string(r, f"{path}.requirements[{i}]", nonempty=True)
                for i, r in enumerate(requirements)
            ),
            _string(data["template_text"], f"{path}.template_text"),
            _string(data["template_code"], f"{path}.template_code"),
        )
    return result
