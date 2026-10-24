# ЛР 1 · Этап А

[Все отчёты](REPORT.md) · [ЛР 1](LAB1.md)
Python Core. В чистом окружении Python 3.12 выполните из корня проекта
```sh
python -m pip install --no-index dist/*.whl
python -m unittest discover -v
labschool import data/lecture.jsonl --assignments data/assignments.json
labschool import data/invalid_submissions.jsonl --assignments data/assignments.json
```
В последней команде ожидается код 1. Контракт версии 1 приведён в src/labschool/models.py и parser.py. Поля декларации — used, tool, purpose, verified_by_student. Смена содержимого требует нового ID. Даты этапов восстановлены ретроспективно.

Импорты из лекции через src/school_lab и команда python -m school_lab.cli используют те же модели и сервисы, что и labschool.

Проверка сборки lab-1-stage-a от 12 декабря 2026 г. Из исходников и после установки wheel прошли все тесты (49). Восстановленные даты этапов сохранены. Для каждого тега используйте чистое окружение.
