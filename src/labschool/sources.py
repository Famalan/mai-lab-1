from collections.abc import Iterable, Iterator
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import BinaryIO, Protocol, Self


@dataclass(frozen=True)
class SourceRecord:
    line: int
    payload: object


class SubmissionSource(Protocol):
    @property
    def closed(self) -> bool: ...
    def __enter__(self) -> Self: ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...
    def __iter__(self) -> Iterator[SourceRecord]: ...


class JsonlSource:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._file: BinaryIO | None = None

    @property
    def closed(self) -> bool:
        return self._file is None or self._file.closed

    def __enter__(self) -> Self:
        if not self.closed:
            raise RuntimeError("Источник уже открыт")
        self._file = self.path.open("rb")
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._file is not None:
            self._file.close()

    def __iter__(self) -> Iterator[SourceRecord]:
        if self.closed or self._file is None:
            raise RuntimeError("Используйте источник внутри with")
        for line, payload in enumerate(self._file, 1):
            yield SourceRecord(line, payload)


class InMemorySource:
    def __init__(self, records: Iterable[object]) -> None:
        self._records = tuple(deepcopy(list(records)))
        self._closed = True

    @property
    def closed(self) -> bool:
        return self._closed

    def __enter__(self) -> Self:
        if not self.closed:
            raise RuntimeError("Источник уже открыт")
        self._closed = False
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._closed = True

    def __iter__(self) -> Iterator[SourceRecord]:
        if self.closed:
            raise RuntimeError("Используйте источник внутри with")
        for line, payload in enumerate(self._records, 1):
            if self.closed:
                raise RuntimeError("Источник уже закрыт")
            yield SourceRecord(line, deepcopy(payload))


from contextlib import nullcontext
from io import StringIO


class StringSource:
    def __init__(self, stream: StringIO) -> None:
        self.stream = stream

    def open(self) -> nullcontext[Iterator[SourceRecord]]:
        return nullcontext(
            (SourceRecord(n, line) for n, line in enumerate(self.stream, 1))
        )
