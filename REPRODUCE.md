# Независимая проверка релиза

Просьба студенту или преподавателю с доступом к репозиторию выполнить в новом каталоге на macOS или Linux с Python 3.12 следующие команды.

```sh
git clone --branch release-1.0 --depth 1 https://github.com/Famalan/mai-lab-1.git lab-check
cd lab-check
sh scripts/clean_install.sh > independent-run.txt 2>&1
cat independent-run.txt
```

Ожидаются 78 успешных тестов, 12 принятых примеров, три смоделированных отказа и один успешный отчёт с двумя решениями. Приложите independent-run.txt, дату, ОС, версию Python и замечания. Перед отправкой удалите персональные пути.

Статус независимого запуска пока не подтверждён. [Локальная автоматическая проверка](results/clean-install.txt) выполнена отдельно.
