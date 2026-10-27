# LabSchool · Python Core

[Все отчёты](REPORT.md) · [ЛР 1](LAB1.md)

Один пакет для проверки учебных сдач. Исходный код студента рассматривается как текст. Все примеры учебные. Этапы отмечены тегами lab-N-stage-a и lab-N. Даты этапов восстановлены по учебным неделям. Первоначальный снимок сохранён как lab-1-original.

## Установка из корня проекта

Python 3.12, стандартная библиотека. Для локальной разработки вместо установки wheel можно выполнить `python -m pip install -e . -e examples/ai-declaration-plugin`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index dist/*.whl
python -m unittest discover -v
labschool import data/lecture.jsonl --assignments data/assignments.json
labschool analyze data/submissions.jsonl --assignments data/assignments.json --plugins
python scripts/defense.py
```

[ЛР 1 · Приём и расширяемость](LAB1.md). Для демонстрации конфликта выполните `labschool import data/invalid_submissions.jsonl --assignments data/assignments.json`. Код выхода 1 означает частичный успех, 2 — ошибку запуска. Команда `python scripts/verify.py` обновляет результаты проверок установленного пакета в results.

Импорты из лекции через src/school_lab и команда python -m school_lab.cli используют те же модели и сервисы, что и labschool.

Проверка сборки lab-1 от 12 декабря 2026 г. Из исходников и после установки wheel прошли все тесты (51). Восстановленные даты этапов сохранены. Для каждого тега используйте чистое окружение.
