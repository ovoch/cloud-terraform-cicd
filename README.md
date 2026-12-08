# Лабораторная работа №5 — JWT Auth (Вариант 15) + Тесты + Мониторинг + CI/CD

Проект является прямым развитием Лабораторной работы №4 (`models.py`, `schemas.py`, `repository.py`, `service.py`, `routes.py` сохранены 1-в-1).

## Быстрый старт (Docker Compose)
```powershell
docker compose up --build -d
docker compose ps
```
Открой в браузере:
- Swagger UI: http://127.0.0.1:8000/docs
- Healthcheck: http://127.0.0.1:8000/health
- Metrics: http://127.0.0.1:8000/metrics

## Локальный запуск тестов
1. Скопируй `.env.example` в `.env`:
```powershell
Copy-Item .env.example .env
```
2. Установи зависимости и запусти юнит-тесты:
```powershell
py -m pip install -r requirements-dev.txt
pytest tests/test_unit.py -v
```
3. Создай базу `lab5` в локальном PostgreSQL и запусти интеграционные тесты:
```powershell
py -c "import asyncio, asyncpg; loop = asyncio.new_event_loop(); c = loop.run_until_complete(asyncpg.connect('postgresql://postgres:321456@127.0.0.1:5432/postgres')); loop.run_until_complete(c.execute('CREATE DATABASE lab5')); loop.run_until_complete(c.close()); loop.close(); print('DB lab5 created!')"
pytest tests/test_integration.py -v
```

## CI/CD на GitHub Actions
1. Запушь папку `lab5` в ветку `main` репозитория на GitHub.
2. На вкладке **Actions** автоматически запустятся 3 стадии:
   - `Stage 1: Build & Unit Tests`
   - `Stage 2: Staging Deploy & Integration Tests` (с service-контейнером `postgres:16-alpine`)
   - `Stage 3: Deploy Production` (публикация в GHCR с тегами `sha-...` и `latest`)
3. Для отката открой **Actions -> Rollback Production -> Run workflow** и укажи стабильный тег `sha-...`.
