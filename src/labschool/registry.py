from collections.abc import Callable
from importlib.metadata import entry_points

from .analyzers import LengthAnalyzer, TemplateAnalyzer
from .contracts import Analyzer
from .errors import ConfigurationError

AnalyzerFactory = Callable[[], Analyzer]


class AnalyzerRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, AnalyzerFactory] = {}

    def register(self, name: str, factory: AnalyzerFactory) -> None:
        if not name.strip() or name in self._factories or not callable(factory):
            raise ConfigurationError(
                name, "Имя должно быть непустым и уникальным, фабрика - вызываемой"
            )
        self._factories[name] = factory

    def create(self, name: str) -> Analyzer:
        if name not in self._factories:
            raise ConfigurationError(name, "Неизвестный анализатор")
        try:
            analyzer = self._factories[name]()
            if not callable(getattr(analyzer, "analyze", None)):
                raise TypeError("Фабрика не вернула Analyzer")
            return analyzer
        except Exception as exc:
            raise ConfigurationError(
                name, f"Не удалось создать анализатор: {exc}"
            ) from exc

    def names(self) -> tuple[str, ...]:
        return tuple(self._factories)

    def load_entry_points(self) -> None:
        for point in sorted(
            entry_points(group="labschool.analyzers"), key=lambda p: p.name
        ):
            try:
                factory = point.load()
            except Exception as exc:
                raise ConfigurationError(
                    point.name, f"Не удалось загрузить плагин: {exc}"
                ) from exc
            self.register(point.name, factory)


def default_registry(*, plugins: bool = False) -> AnalyzerRegistry:
    registry = AnalyzerRegistry()
    registry.register("length", LengthAnalyzer)
    registry.register("template", TemplateAnalyzer)
    if plugins:
        registry.load_entry_points()
    return registry
