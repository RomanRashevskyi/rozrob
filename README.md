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

<!-- stage-3 -->

## Етап 3: Swagger, тести, файли

### Swagger / OpenAPI

<http://localhost:8000/docs> (Swagger UI), <http://localhost:8000/redoc>, <http://localhost:8000/openapi.json>.
Теги мають описи, схеми запитів — приклади (`Example Value`), помилки задокументовані
як `ProblemDetails` (RFC 7807), `operationId` — стабільні (`create_course`, `upload_lesson_material`).

### Матеріали уроків (PDF / MP4)

| Метод | Шлях | Опис |
|-------|------|------|
| POST | `/lessons/{id}/material` | Завантажити файл (`multipart/form-data`, поле `file`); новий замінює старий |
| GET | `/lessons/{id}/material` | Отримати файл (`Content-Type` за типом; Range-запити для відео) |
| DELETE | `/lessons/{id}/material` | Видалити файл |

Правила валідації:

- дозволені типи: `application/pdf`, `video/mp4` → інакше **415**;
- вміст має відповідати типу (сигнатури `%PDF-` / `ftyp`), а не лише заголовку → інакше **415**;
- розмір ≤ `MAX_UPLOAD_SIZE_MB` (за замовчуванням 50) → інакше **413**;
- порожній файл → **422**;
- ім'я файлу на диску генерується сервером (`uploads/lessons/<id>/<uuid>.ext`), ім'я від клієнта ігнорується;
- файли видаляються разом з уроком/курсом і при заміні.

Нові змінні `.env`: `UPLOAD_DIR` (за замовчуванням `uploads`), `MAX_UPLOAD_SIZE_MB`,
необов'язково `TEST_DATABASE_URL`. Папка `uploads/` додана в `.gitignore`.

### Тести

```bash
pip install -r requirements.txt
docker compose up -d db
pytest -v
```

Тести використовують **окрему БД** `<основна>_test` (наприклад, `olp_test`): вона створюється
автоматично, схема будується з моделей, а між тестами таблиці очищаються. Ім'я тестової БД мусить
закінчуватись на `_test` — інакше тести не запустяться (захист основної БД). Файли пишуться у тимчасову
папку pytest. Покриття: health, формат RFC 7807, CRUD курсів/уроків/записів, пагінація, фільтри,
сортування, завантаження/віддача/видалення файлів та їх валідація.

```bash
pytest tests/test_materials.py -v        # лише файли
pytest -k enrollment                     # за ключовим словом
```

<!-- stage-4 -->

## Етап 4: конфіги, фонові задачі, зовнішній API, індекси

### Конфігурація dev / test / prod

Клас налаштувань обирається за `ENVIRONMENT` (`dev` | `test` | `prod`). Джерела значень від
нижчого пріоритету до вищого: значення за замовчуванням → `.env` → `.env.<environment>` →
змінні середовища процесу. Файли `.env*` не потрапляють у git (дозволені лише `*.example`).

| Параметр | dev | test | prod |
|----------|-----|------|------|
| `DEBUG` | true | false | **має бути false** |
| `LOG_LEVEL` | DEBUG | WARNING | INFO |
| Swagger UI (`DOCS_ENABLED`) | так | так | **вимкнено** |
| `DB_ECHO` | за потреби | — | **має бути false** |
| пароль БД | будь-який | будь-який | **не дефолтний** |

Prod перевіряється при старті: небезпечна конфігурація (debug, SQL-echo, дефолтний пароль БД)
не дозволяє застосунку запуститись. Приклад для prod — `.env.prod.example`.

```bash
ENVIRONMENT=prod uvicorn app.main:app   # з коректним .env.prod / змінними середовища
```

### Фонові задачі (`BackgroundTasks`)

| Подія | Фонова задача |
|-------|---------------|
| `POST /lessons/{id}/material` | Сповіщення студентів курсу про новий матеріал (симуляція, запис у лог `app.tasks.notifications`) |
| `PUT /lessons/{id}/external-video` | Завантаження метаданих відео через oEmbed → `lessons.external_video_metadata` (`pending` → `ready` / `failed`) |

Задача виконується після відправлення відповіді, має власну сесію БД і не кидає винятків назовні.

### Зовнішній REST API (oEmbed YouTube / Vimeo)

| Метод | Шлях | Опис |
|-------|------|------|
| GET | `/external/video-metadata?url=` | Метадані відео; заголовок `X-Cache: HIT/MISS` |
| PUT | `/lessons/{id}/external-video` | Прикріпити відео (**202 Accepted**, метадані у фоні) |
| DELETE | `/lessons/{id}/external-video` | Відкріпити відео |

`httpx`: тайм-аут (`OEMBED_TIMEOUT_SECONDS`), retry з експоненційною паузою лише для збоїв мережі,
429 та 5xx (`OEMBED_MAX_RETRIES`), без редиректів; успішні відповіді кешуються в пам'яті
(`OEMBED_CACHE_TTL_SECONDS`). Помилки: 404 — відео немає, 502 — збій провайдера, 504 — тайм-аут,
422 — непідтримуване посилання. Дозволені лише хости YouTube/Vimeo, запит йде на фіксований
ендпоінт провайдера (захист від SSRF).

### Індекси та EXPLAIN ANALYZE

Міграція `0002_add_indexes`:

```bash
alembic upgrade head
alembic check            # моделі == схема БД
docker compose exec db psql -U olp_user -d olp -c "\di"
```

Індекси: `courses (created_at, id)`, `courses (teacher_id, created_at, id)`, частковий
`courses (created_at, id) WHERE is_published`, а також індекси для зовнішніх ключів
`enrollments.course_id`, `progress.lesson_id`, `quizzes.lesson_id`,
`quiz_submissions.quiz_id / student_id`. Поля, що вже ведучі в `UNIQUE`
(`lessons.course_id`, `enrollments.student_id`, `progress.enrollment_id`), окремого індексу
не потребують.

Вимірювання до/після (окрема БД `<основна>_bench`, робочі дані не чіпаються):

```bash
python -m scripts.explain_demo            # ~100 тис. курсів, ~300 тис. записів
python -m scripts.explain_demo --plans    # з повними планами виконання
```

Вручну для одного запиту:

```bash
docker compose exec db psql -U olp_user -d olp_bench -c \
  "EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM courses ORDER BY created_at DESC, id DESC LIMIT 20"
```

Сортування списків тепер використовує однаковий напрямок для основного поля та `id`
(`created_at DESC, id DESC`), тому B-tree індекс `(created_at, id)` читається без окремого
кроку сортування.

<!-- stage-5 -->

## Етап 5: JWT-автентифікація

### Ендпоінти

| Метод | Шлях | Опис |
|-------|------|------|
| POST | `/auth/register` | Реєстрація (роль завжди `student`), пароль → Argon2id |
| POST | `/auth/login` | Пара токенів `access` + `refresh` |
| POST | `/auth/refresh` | Ротація: старий refresh відкликається, видається нова пара |
| POST | `/auth/logout` | Відкликання сесії (`204`, ідемпотентно) |
| GET | `/auth/me` | **Захищений** ендпоінт: потрібен `Authorization: Bearer <access>` |

Захист ендпоінта — залежність `CurrentUserDep` (`app/api/deps.py`). Решту ендпоінтів (курси,
уроки, записи) буде захищено разом з ролями на Етапі 6.

### Як це працює

- **Паролі:** Argon2id (параметри в `ARGON2_*`), у БД лише хеш; перевірка в окремому потоці;
  для відсутнього email перевіряється «пустушка», щоб час відповіді не видавав існування акаунта.
- **Access-токен:** JWT (HS256), живе `ACCESS_TOKEN_EXPIRE_MINUTES` (15 хв). Claims: `iss`, `sub`,
  `sid` (сесія), `type`, `jti`, `iat`, `exp`. Алгоритм зафіксований (захист від `alg=none`).
- **Refresh-токен:** JWT, живе `REFRESH_TOKEN_EXPIRE_DAYS` (7 днів), **одноразовий**: у таблиці
  `refresh_tokens` зберігається лише `jti`, спільний `family_id` об'єднує токени однієї сесії.
- **Відкликання:** `logout` заповнює `revoked_at` для всієї сесії. Access-токени перевіряються на
  активність сесії, тож після виходу вони перестають працювати одразу.
- **Повторне використання refresh-токена** = ознака викрадення → відкликається вся сесія.
- Прибирання прострочених токенів: `python -m scripts.purge_tokens` (запускати за розкладом).

### Конфігурація

| Змінна | dev / test | prod |
|--------|------------|------|
| `JWT_SECRET_KEY` | є небезпечне значення за замовчуванням | **обов'язкова**, ≥ 32 символи, не дефолтна |
| `ARGON2_*` | 3 / 64 MiB / 4 (у тестах дешевше) | не слабше 2 ітерацій та 19 MiB |

Згенерувати ключ: `python -c "import secrets; print(secrets.token_urlsafe(64))"`.

### Запуск

```bash
pip install -r requirements.txt     # + PyJWT, argon2-cffi, email-validator
alembic upgrade head                 # міграція 0003: таблиця refresh_tokens
python -m scripts.seed               # тестові користувачі, пароль Password123!
```

### Приклад сценарію

```bash
curl -s -X POST localhost:8000/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"student1@example.com","password":"Password123!"}'
```

У Swagger UI: виконайте `/auth/login`, натисніть **Authorize**, вставте `access_token`.
