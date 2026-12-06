# Online Learning Platform (Платформа онлайн-навчання)

Навчальний проєкт з дисципліни «Розробка клієнт-серверних застосунків» (семестр 7).
Монолітний застосунок на FastAPI з багатошаровою архітектурою
(`routers → services → repositories → models`), готовий до розділення на мікросервіси у 8-му семестрі.

## Технологічний стек
Python 3.11+, FastAPI (async), PostgreSQL 16, SQLAlchemy 2.0 (async, asyncpg), Alembic,
Pydantic v2 / pydantic-settings, Ruff.

## Вимоги
- Python 3.11+
- Docker та Docker Compose (для PostgreSQL) або локально встановлений PostgreSQL 14+

## Запуск «з нуля»

```bash
# 1. Клонування та віртуальне оточення
git clone <repo-url> online-learning-platform
cd online-learning-platform
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Конфігурація
cp .env.example .env               # Windows: copy .env.example .env
# за потреби змініть паролі у .env

# 3. База даних
docker compose up -d db
docker compose ps                  # статус має бути "healthy"

# 4. Міграції
alembic upgrade head

# 5. Запуск сервера
uvicorn app.main:app --reload
```

Перевірка: <http://localhost:8000/health>, Swagger UI: <http://localhost:8000/docs>.

## Міграції

```bash
alembic upgrade head                              # застосувати всі
alembic downgrade -1                              # відкотити останню
alembic revision --autogenerate -m "опис зміни"   # згенерувати нову
alembic check                                     # перевірити, що моделі == схема БД
```

## Якість коду

```bash
ruff check .
ruff format .
```

## Структура

| Шлях | Призначення |
|------|-------------|
| `app/routers` | HTTP-ендпоінти (контролери), без бізнес-логіки |
| `app/services` | Бізнес-логіка, межі транзакцій |
| `app/repositories` | Доступ до БД (SQLAlchemy-запити) |
| `app/models` | ORM-моделі |
| `app/schemas` | Pydantic-схеми запитів/відповідей |
| `app/core` | Конфігурація, винятки |
| `app/db` | Base, engine, сесії |
| `alembic/` | Міграції |

## Змінні середовища

| Змінна | Опис |
|--------|------|
| `DATABASE_URL` | Рядок підключення (`postgresql+asyncpg://...`) |
| `ENVIRONMENT` | `dev` / `test` / `prod` |
| `DEBUG` | Режим налагодження |
| `DB_ECHO` | Логування SQL |
| `POSTGRES_*` | Параметри контейнера БД |
