# Лабораторная работа 1. Приём работ и расширяемые анализаторы

Траектория: **Python Core**. Выполнены этапы А и Б и углубление Core: внешний анализатор через entry points и типизированный декоратор времени. Python 3.11+, без зависимостей во время выполнения. В исходниках, тестах и скриптах нет комментариев и docstring.

Исходный PDF содержит задание, но приложенные к нему памятка общего контракта и файлы корпуса отсутствуют. Поэтому `data/` содержит **синтетические демонстрационные записи**, а ниже зафиксирована локальная схема версии 1.0. Совместимость с отсутствующей памяткой не проверена.

## Быстрый запуск

Выполнять из каталога проекта. В комплекте есть готовые wheel-файлы в `dist/`; этот вариант устанавливается без сети и без setuptools:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links dist labschool-core labschool-ai-declaration
.venv/bin/python -m unittest discover -v
.venv/bin/labschool import data/submissions.jsonl --assignments data/assignments.json
.venv/bin/labschool analyze data/submissions.jsonl --assignments data/assignments.json
.venv/bin/python scripts/defense.py
```

В Windows путь к интерпретатору: `.venv\Scripts\python.exe`, к CLI: `.venv\Scripts\labschool.exe`.

Установка из исходников вместо готовых wheel-файлов:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/python -m pip install ./examples/ai-declaration-plugin
```

Для сборки wheel-файлов из исходников:

```bash
.venv/bin/python -m pip install setuptools wheel
.venv/bin/python -m pip wheel --no-build-isolation --no-deps --wheel-dir dist . examples/ai-declaration-plugin
```

Полная повторная проверка сохраняет результаты в `results/`:

```bash
.venv/bin/python scripts/verify.py
```

## CLI и демонстрация конфликта

```bash
.venv/bin/labschool import data/invalid_submissions.jsonl --assignments data/assignments.json
.venv/bin/labschool analyze data/submissions.jsonl --assignments data/assignments.json --analyzer template
.venv/bin/labschool analyze data/submissions.jsonl --assignments data/assignments.json --plugins --analyzer ai-declaration
```

Корректный импорт: `accepted=["demo-001", "demo-002"]`, `duplicate=["demo-001"]`, `errors=[]`. Код выхода 0.

Импорт файла с ошибками: приняты `demo-001` и `demo-002`, семь ошибок с номерами строк; на строке 6 возникает `conflict`. Код выхода 1 ожидаем: файл обработан полностью. Исходная запись сохранена. Код выхода 2 означает ошибку файла или конфигурации до импорта. При ошибке анализатора остальные анализаторы и сдачи продолжают обрабатываться.

Один запуск использует один новый in-memory репозиторий. Между запусками CLI состояние не сохраняется. Поэтому конфликтный пример включает исходную и изменённую записи в одном файле.

## Структура

```text
src/labschool/
  models.py       dataclass-модели
  parser.py       разбор JSON и валидация входа
  errors.py       доменные ошибки
  repository.py   Protocol и in-memory репозиторий
  intake.py       приём, дедупликация и пакетный импорт
  sources.py      Protocol, JSONL и in-memory источники
  contracts.py    Analyzer, AnalysisContext, SubmissionLookup
  analyzers.py    LengthAnalyzer и TemplateAnalyzer
  registry.py     реестр фабрик и загрузка entry points
  analysis.py     центральный сервис и проверка результата
  timing.py       декоратор с ParamSpec, TypeVar и wraps
  cli.py          адаптер командной строки
tests/            45 тестов
data/             синтетический корпус и требования
examples/ai-declaration-plugin/  отдельный устанавливаемый пакет
scripts/          проверка, замеры и демонстрация защиты
results/          фактические результаты запусков
output/pdf/       отчёт для сдачи
REPORT.md         текстовый отчёт
AI_USAGE.md       декларация использования AI
```

## Локальный контракт данных

Каждая физическая строка JSONL содержит один объект с ровно следующими полями:

| Поле | Тип и правило |
|---|---|
| submission_id | Непустая строка, уникальна для версии сдачи |
| student_id | Непустая строка |
| assignment_id | Непустая строка, ссылка на известное задание |
| submitted_at | ISO 8601: дата, `T`, время с секундами, опционально 1–6 знаков дроби, зона `Z` или `±HH:MM` |
| text | Строка; пустая разрешена |
| code | Строка; пустая разрешена, никогда не исполняется |
| ai_declaration | Объект с ровно `used: bool` и `description: str` |

При `used=true` описание должно содержать хотя бы один непробельный символ. Значение `1` не заменяет `true`. Неизвестные и отсутствующие поля, неверные типы и несуществующие даты отклоняются. Пустая JSONL-строка считается ошибкой формата. Повторяющиеся ключи JSON, NaN и повреждённый UTF-8 отклоняются. За одну некорректную запись возвращается первая обнаруженная ошибка.

`assignments.json` содержит массив объектов с полями `assignment_id`, `title`, `requirements` (массив непустых строк), `template_text` и `template_code`. Шаблоны текста и кода разделены. Неизвестные поля и повторные идентификаторы заданий запрещены.

Хеш: SHA-256 от JSON всех полей принятой сдачи с сортировкой ключей, без отступов, в UTF-8. Timestamp приводится к UTC; порядок ключей и эквивалентные зоны не влияют на хеш. Текст, код и описание не обрезаются и не нормализуются. Один идентификатор и один хеш возвращают **тот же объект**; другой хеш приводит к `conflict` без перезаписи. Новая версия требует нового `submission_id`.

`AnalysisReport` версии схемы `1.0` включает `submission_id`, `analyzer_id`, `analyzer_version`, `rubric_feedback`, `evidence`, `similarity`, `score`, `metrics`. У каждого элемента `rubric_feedback` есть критерий, пояснение и `score=null`. Общий `score=null`: автоматическая оценка качества не выставляется.

`LengthAnalyzer` считает строки, для которых `line.strip()` непусто, отдельно в тексте и коде. `TemplateAnalyzer` сравнивает строки точно, с учётом пробелов и регистра. Пустые строки шаблона игнорируются; каждое вхождение в сдаче учитывается отдельно. `similarity = число совпавших непустых строк / число всех непустых строк текста и кода`; для пустого содержимого результат 0.0. Это доля разрешённого шаблона, а не оценка плагиата.

Evidence содержит `field`, `start_line`, `end_line`, `excerpt`, `message`. Нумерация начинается с 1 и включает пустые строки исходного содержимого; CRLF считается одним переводом строки. Совпадения шаблона представлены отдельными однострочными диапазонами. Сервис проверяет границы и соответствие `excerpt` оригиналу.

## Расширение и защита

Контракт: `analyze(submission, context) -> AnalysisReport`. Контекст передаёт неизменяемый `Assignment` с требованиями и интерфейс чтения принятых сдач. Анализаторы не обязаны наследоваться от базового класса: достаточно соответствовать `Protocol` по структуре. Центральный сервис получает реестр и не перечисляет классы анализаторов.

Внешний пакет объявляет группу `labschool.analyzers` в своём `pyproject.toml`. Установка пакета и флаг `--plugins` подключают `ai-declaration`; центральный сервис остаётся прежним. По умолчанию сторонние entry points не загружаются. Фабрика имеет тип `Callable[[], Analyzer]`.

```bash
.venv/bin/python scripts/defense.py
```

Демонстрация выводит три зарегистрированных анализатора, результат корректной декларации и защитную проверку доменного объекта с `used=true` и пустым описанием. Последний объект создаётся явно, минуя приём: обычный parser такую запись отклоняет раньше.

Ответы для защиты и ограничения приведены в `REPORT.md`. Основная ветка репозитория - `main`. История содержит один коммит «Лабораторная работа 1» и тег `lab-1`. В ZIP вложен `lab-1.bundle` с историей и тегом. Восстановление отдельного репозитория:

```bash
git clone lab-1.bundle restored-lab
git -C restored-lab checkout lab-1
```
