# Разработка

Используйте Python 3.14 и uv. Установите зависимости через `uv sync --locked`. Выполните `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run mypy src` и `uv run pytest`. Тесты используют заглушки и не обращаются к рабочему ящику. Сообщения коммитов оформляйте на английском по Conventional Commits.
