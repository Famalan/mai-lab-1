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

## [ЛР 2 · Сходство](LAB2.md)

```sh
python scripts/corpus.py
python scripts/evaluate.py
labschool analyze data/lecture.jsonl --assignments data/assignments.json --analyzer similarity
python -m unittest tests.test_similarity -v
```

## [ЛР 3 · Конкурентность и состояние](LAB3.md)

```sh
labschool batch data/lecture.jsonl --assignments data/assignments.json --concurrency-limit 3 --queue-limit 20
labschool submit data/submissions.jsonl --assignments data/assignments.json --db school.db
labschool analyze demo-001 --assignments data/assignments.json --analyzer template --key run-1 --db school.db
python scripts/performance.py
python -m unittest tests.test_jobs tests.test_storage -v
```

Скопируйте job_id из JSON в переменную JOB. В новом процессе работают `labschool status "$JOB" --db school.db` и `labschool report "$JOB" --db school.db`. После остановки всех исполнителей `labschool recover --db school.db` помечает незавершённые попытки как failed. Для нового запуска укажите новый ключ.

## [ЛР 4 · Надёжность и релиз](LAB4.md)

Релиз закреплён тегом `release-1.0`. Для проверки из корня чистого клона на macOS или Linux нужны Python 3.12 с venv и sh. Сеть после клонирования не требуется.

```sh
sh scripts/clean_install.sh
python scripts/demo.py
```

Первая команда создаёт временное окружение и запускает тесты вне исходного каталога. Вторая использует установленный в активном окружении пакет, создаёт отдельную временную БД и показывает аварийные остановки, повтор, историю преподавателя и представление студента. Пример вывода находится в [results/demo.json](results/demo.json). Три ожидаемых отказа соответствуют остановке до записи, неисправному плагину и недоступной зависимости.

Для ручного сценария после ЛР 3 используйте job_id успешного запуска.

```sh
labschool report "$JOB" --db school.db
labschool decide "$JOB" --teacher teacher-demo --outcome needs_clarification --rationale "Объясните выбор алгоритма" --db school.db
labschool decide "$JOB" --teacher teacher-demo --outcome no_issue --rationale "Получено пояснение" --db school.db
labschool history "$JOB" --db school.db
labschool feedback "$JOB" --student student-demo-01 --db school.db
labschool diagnostics --db school.db
```

Для пересборки в окружении с setuptools и wheel выполните `python -m pip wheel --no-build-isolation --no-deps . examples/ai-declaration-plugin -w dist`. При переходе между тегами используйте новое окружение, поскольку учебные сборки имеют общий номер пакета.

[Инструкция для независимого запуска](REPRODUCE.md) · [Применение ИИ](AI_USAGE.md)

Импорты из лекции через src/school_lab и команда python -m school_lab.cli используют те же модели и сервисы, что и labschool.

Команда batch возвращает 1 при ошибке импорта или любого задания. При сбое записи исполнитель изолирует ошибку и пытается сохранить failed с кодом storage_error. Если недоступно и хранилище статуса, возвращается storage_unavailable. После восстановления доступа проверьте историю перед повтором.

При сравнении AST исходный код разбирается целиком. Поддеревья, пересекающие шаблон, пропускаются. Остальные получают номера исходных строк. Заново создать корпус можно командой python scripts/corpus.py.

Проверка сборки lab-4 от 12 декабря 2026 г. Из исходников и после установки wheel прошли все тесты (78). Восстановленные даты этапов сохранены. Для каждого тега используйте чистое окружение.
