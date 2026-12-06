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

<!-- stage-2 -->

## API (Етап 2)

Swagger UI: <http://localhost:8000/docs>. Схема БД не змінювалась — нова міграція не потрібна.

### Тестові дані

```bash
python -m scripts.seed
```

Створює admin (id=1), teacher (id=2) та двох студентів (id=3, id=4) на порожній БД.
Реєстрація та логін з'являться на Етапі 5.

### Ендпоінти

| Метод | Шлях | Опис |
|-------|------|------|
| POST | `/courses` | Створити курс (`teacher_id` — роль teacher/admin) |
| GET | `/courses` | Список: `limit`, `offset`, `search`, `teacher_id`, `is_published`, `sort_by`, `order` |
| GET | `/courses/{id}` | Курс + викладач + уроки (без N+1) |
| PATCH | `/courses/{id}` | Часткове оновлення |
| DELETE | `/courses/{id}` | Видалення (каскад) |
| POST | `/courses/{id}/lessons` | Додати урок (`order_index` опційний) |
| GET | `/courses/{id}/lessons` | Список уроків: `limit`, `offset`, `search`, `sort_by`, `order` |
| GET / PATCH / DELETE | `/lessons/{id}` | Робота з одним уроком |
| POST | `/enrollments` | Записати студента на опублікований курс |
| GET | `/enrollments` | Список: `limit`, `offset`, `student_id`, `course_id`, `sort_by`, `order` |
| GET / DELETE | `/enrollments/{id}` | Запис / скасування запису |

### Пагінація, фільтрація, сортування

Списки повертають `{"items": [...], "total": N, "limit": 20, "offset": 0, "has_more": false}`.
`limit` — 1…100 (за замовчуванням 20), `offset` ≥ 0. Поля сортування обмежені білим списком
(`sort_by`), напрямок — `order=asc|desc`.

### Формат помилок (RFC 7807)

Усі помилки мають `Content-Type: application/problem+json`:

```json
{
  "type": "urn:olp:problem:not-found",
  "title": "Resource Not Found",
  "status": 404,
  "detail": "Course with id=999 not found",
  "instance": "/courses/999"
}
```

Помилки валідації (422) додатково містять масив `errors` з полями `field`, `message`, `code`.

### Перевірка відсутності N+1

Увімкніть `DB_ECHO=true` у `.env`, перезапустіть сервер і викличте `GET /courses` та
`GET /courses/{id}`: у лозі кількість SQL-запитів не залежить від кількості курсів чи уроків
(список — COUNT + один SELECT із JOIN викладача; деталі — SELECT із JOIN + один `IN`-запит уроків).
