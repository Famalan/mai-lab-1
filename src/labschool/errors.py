class DomainError(Exception):
    def __init__(self, code: str, field: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.field = field
        self.message = message

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "field": self.field, "message": self.message}


class FormatError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__("invalid_json", "json", message)


class SchemaError(DomainError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__("schema_error", field, message)


class UnsupportedVersionError(SchemaError):
    def __init__(self) -> None:
        super().__init__("schema_version", "Поддерживается версия схемы 1")
        self.code = "unsupported_version"


class ConflictError(DomainError):
    def __init__(self, submission_id: str) -> None:
        super().__init__(
            "conflict",
            "submission_id",
            f"Идентификатор {submission_id!r} уже принят с другим содержимым",
        )


class AnalysisError(DomainError):
    def __init__(self, analyzer_id: str, message: str) -> None:
        super().__init__("analyzer_error", analyzer_id, message)


class ConfigurationError(DomainError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__("configuration_error", field, message)


class TransientError(DomainError):
    def __init__(self) -> None:
        super().__init__("unavailable", "dependency", "Временная недоступность")
