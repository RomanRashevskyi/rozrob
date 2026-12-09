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

<!-- stage-6 -->

## Етап 6: ролі, власність та HTTP-безпека

### Рольова модель

| Роль | Що може |
|------|---------|
| `student` | переглядає опубліковані курси й уроки, записується на курс **для себе**, бачить власні записи |
| `teacher` | створює курси, редагує/видаляє **лише власні** курси, уроки, матеріали, зовнішнє відео; бачить записи на свої курси та власні чернетки |
| `admin` | усе вище для будь-яких курсів, бачить усі записи, змінює ролі (`PATCH /users/{id}/role`) |

Нові акаунти завжди `student`; роль можна підвищити лише адміністратором. Роль береться з БД
на кожен запит (а не з токена), тому зміна діє негайно.

### Матриця доступу (скорочено)

| Дія | anon | student | teacher (власник) | teacher (чужий) | admin |
|-----|------|---------|-------------------|-----------------|-------|
| Перегляд опублікованого курсу/уроку/файлу | 401 | 200 | 200 | 200 | 200 |
| Перегляд чужої чернетки | 401 | 404 | 200 | 404 | 200 |
| `POST /courses` (автор = токен) | 401 | 403 | 201 | 201 | 201 |
| `PATCH/DELETE` курсу, уроків, матеріалів | 401 | 403 | 200/204 | **403** | 200/204 |
| `POST /enrollments` (для себе) | 401 | 201 | 403 | 403 | 403 |
| `GET /enrollments` | 401 | свої | на свої курси | на свої курси | усі |
| `PATCH /users/{id}/role` | 401 | 403 | 403 | 403 | 200 |

Повна матриця (25 сценаріїв × 6 акторів = 150 перевірок) — у `tests/test_permissions.py`; окремий тест
перевіряє, що жоден захищений ендпоінт не лишився поза матрицею.

### Статуси: 401 / 403 / 404

- **401 Unauthorized** — немає, недійсний, прострочений або відкликаний токен
  (заголовок `WWW-Authenticate: Bearer`). Повторний вхід може допомогти.
- **403 Forbidden** — токен дійсний, але роль не підходить або ресурс чужий. Повторний вхід
  нічого не змінить.
- **404 Not Found** — ресурсу немає **або він прихований** від цього користувача (чужа
  чернетка), щоб не розкривати факт її існування.

Автентифікація завжди перевіряється раніше за валідацію тіла запиту: анонім отримує 401, а не 422.

### CORS

Білий список origin задається в `CORS_ALLOWED_ORIGINS` (через кому, формат
`scheme://host[:port]`, без `*` та `/` в кінці). Порожній список = CORS вимкнено (лише
same-origin). У prod дозволені тільки `https://`-origin. Дозволені методи: GET, POST, PUT,
PATCH, DELETE, OPTIONS; заголовки: Authorization, Content-Type, Accept. `allow_credentials`
вимкнено: токени передаються в заголовку, cookie не використовуються.

### Заголовки безпеки (`SecurityHeadersMiddleware`)

| Заголовок | Навіщо |
|-----------|--------|
| `X-Content-Type-Options: nosniff` | браузер не вгадує MIME-тип (завантажений файл не стане скриптом) |
| `X-Frame-Options: DENY` | заборона вбудовування у `<iframe>` (clickjacking) |
| `Referrer-Policy: no-referrer` | URL не витікає в `Referer` |
| `Permissions-Policy` | вимкнено камеру, мікрофон, геолокацію, платежі |
| `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` | для JSON-відповідей API |
| `Cache-Control: no-store` | для `/auth/*` (відповіді з токенами не кешуються) |
| `Strict-Transport-Security` | лише у prod (`HSTS_ENABLED`), за HTTPS |

Заголовок `Server: uvicorn` вимикається ключем запуску: `uvicorn app.main:app --no-server-header`.

### Захист від XSS, CSRF та SQL-ін'єкцій

**XSS (міжсайтовий скриптинг).** API віддає лише JSON і файли, HTML не генерується, тому
класичний reflected/stored XSS на боці сервера неможливий. Додатково: `nosniff` і суворий CSP
на JSON-відповідях; користувацький текст (назви, описи, уроки) зберігається як дані й
**не інтерпретується**; завантажені файли проходять перевірку типу й сигнатури, отримують
згенероване сервером ім'я та віддаються з коректним `Content-Type`; з метаданих oEmbed
свідомо відкидається поле `html`. Відповідальність за екранування при відображенні лежить на
клієнті (фреймворки на кшталт React екранують за замовчуванням, не використовуйте
`dangerouslySetInnerHTML` / `innerHTML` для даних із API). Swagger UI у prod вимкнено.

**CSRF (підроблення міжсайтового запиту).** Атака працює, коли браузер **сам** додає облікові
дані (cookie) до запиту. Тут автентифікація йде через заголовок `Authorization: Bearer`, який
браузер автоматично не додає, а `allow_credentials=False` і CORS-білий список не дають чужим
сайтам читати відповіді. Тому CSRF-токени не потрібні. Якщо refresh-токен колись переїде в
cookie, потрібні `HttpOnly`, `Secure`, `SameSite=Strict/Lax` та окремий CSRF-токен.
Токени краще тримати в пам'яті застосунку (не в `localStorage`), бо вони вразливі до XSS.

**SQL-ін'єкції.** Увесь доступ до БД — через SQLAlchemy з **параметризованими запитами**:
значення ніколи не підставляються в SQL рядками. Поля сортування (`sort_by`) проходять через
`Enum` і білий список колонок, пошук використовує `icontains(autoescape=True)` (символи `%`
та `_` екрануються), ідентифікатори в шляхах — цілі числа з валідацією (`gt=0`). Сирий SQL
(`text(...)`) вживається лише у службових скриптах і тестах із константами, без даних
користувача.

### Перевірка

```bash
pytest -v                      # включно з матрицею прав і тестами CORS / заголовків
curl -i localhost:8000/courses # 401 + WWW-Authenticate
curl -I localhost:8000/health  # заголовки безпеки
```

<!-- stage-7 -->

# Етап 7 і підсумок: OAuth2, hardening та архітектура системи

## 1. Що це за система

REST API платформи онлайн-навчання: викладачі створюють курси з уроками й матеріалами (PDF, MP4,
посилання на відео), студенти записуються на курси, адміністратор керує ролями. Монолітний
застосунок на FastAPI з багатошаровою архітектурою; межі шарів і модулів проведено так, щоб у
наступному семестрі розділити його на мікросервіси без переписування логіки.

### Архітектура

```
                  ┌────────────────────────── ASGI middleware (зовні → всередину) ──────────────┐
 клієнт ──HTTPS──▶│ SecurityHeaders → CORS → TrustedHost → BodySizeLimit                         │
                  └──────────────────────────────────────┬───────────────────────────────────────┘
                                                         ▼
   routers (HTTP, валідація Pydantic, залежності: rate limit, автентифікація, ролі)
        │  /health  /auth  /auth/oauth/github  /users  /courses  /lessons  /enrollments  /external
        ▼
   services (бізнес-правила, політики доступу, межі транзакцій)
        │   AuthService · OAuthService · CourseService · LessonService · EnrollmentService
        ▼
   repositories (SQLAlchemy 2.0 async, запити, пагінація, сортування)         integrations
        ▼                                                                      ├─ GitHub OAuth2 (httpx)
   PostgreSQL (Alembic-міграції 0001–0003, індекси)                            ├─ oEmbed YouTube/Vimeo (httpx, TTL-кеш)
                                                                               └─ файлове сховище (uploads/)
   фонові задачі (BackgroundTasks): сповіщення про матеріали, метадані зовнішнього відео
```

### Структура проєкту

| Шлях | Призначення |
|------|-------------|
| `app/routers` | HTTP-контролери без бізнес-логіки |
| `app/services` | бізнес-логіка, політики доступу, транзакції |
| `app/repositories` | доступ до БД |
| `app/models`, `alembic/` | ORM-моделі й міграції |
| `app/schemas` | Pydantic-схеми запитів/відповідей (вхідні — `StrictSchema`) |
| `app/core` | конфіг dev/test/prod, безпека (Argon2, JWT), RFC 7807, middleware, rate limit, OAuth state |
| `app/integrations` | зовнішні API: GitHub OAuth, oEmbed |
| `app/tasks` | фонові задачі |
| `tests/` | інтеграційні та модульні тести (окрема тестова БД) |
| `scripts/` | seed, EXPLAIN-демонстрація, очищення токенів |

### Що зроблено по етапах

| Етап | Зміст |
|------|-------|
| 1 | каркас, PostgreSQL, моделі, Alembic, `/health` |
| 2 | CRUD, `selectinload`/`joinedload` (без N+1), пагінація/фільтри/сортування, RFC 7807 |
| 3 | Swagger, тести з окремою БД, завантаження файлів (MIME, сигнатура, розмір) |
| 4 | конфіги dev/prod, `BackgroundTasks`, `httpx` + retry + TTL-кеш, індекси й `EXPLAIN ANALYZE` |
| 5 | JWT access+refresh, Argon2id, ротація та відкликання refresh-токенів |
| 6 | ролі й власність, 401/403/404, CORS, заголовки безпеки |
| 7 | вхід через GitHub (OAuth2), ліміти розміру запитів, rate limiting, hardening, аудит Mass Assignment |

## 2. Вхід через GitHub (OAuth2 Authorization Code Flow)

```
браузер            наш API                                GitHub
   │ GET /auth/oauth/github/login │                          │
   │─────────────────────────────▶│ state = JWT(jti, exp)    │
   │◀─ 302 → github.com/authorize?state=… + Set-Cookie oauth_state (HttpOnly, SameSite=Lax)
   │────────────────────────────────────────────────────────▶│ користувач дозволяє доступ
   │◀──────────────── 302 → /auth/oauth/github/callback?code=…&state=… ─│
   │ GET callback (+ cookie)      │                          │
   │─────────────────────────────▶│ 1) state == cookie, підпис, строк (інакше 400, GitHub не викликається)
   │                              │ 2) POST /access_token (code + client_secret, «сервер-сервер»)
   │                              │ 3) GET /user, /user/emails (лише verified primary email)
   │◀─ 200 {access_token, refresh_token} (нова сесія платформи); cookie state видалено
```

- **State проти CSRF.** `state` — підписаний JWT зі строком дії; він іде в URL і дублюється в
  HttpOnly-cookie. На callback перевіряються збіг із cookie (за сталий час), підпис і строк.
  Зловмисник не може підсунути жертві свій код: у браузері жертви немає потрібної cookie.
- **Політика ідентичності.** Акаунт впізнається за `(provider, id)`, а **не за email**. Збіг
  email із локальним акаунтом дає `409`, а не автоматичне злиття: реєстрація за паролем не
  підтверджує email, тож автозлиття дозволило б захопити акаунт жертви наперед (pre-hijacking).
- **Явна прив'язка.** Користувач, який уже увійшов, викликає `POST /auth/oauth/github/link` і
  завершує потік у браузері. Одна прив'язка на акаунт, чужий GitHub-акаунт прив'язати не можна.
- Новий акаунт отримує роль `student` і `hashed_password = NULL`; вхід за паролем для нього
  неможливий. Роль від провайдера ніколи не береться.
- **Налаштування:** на GitHub створіть OAuth App (*Settings → Developer settings → OAuth Apps*),
  Callback URL = `OAUTH_REDIRECT_URL`, а `GITHUB_CLIENT_ID` та `GITHUB_CLIENT_SECRET` додайте
  до `.env`. Без них ендпоінти повертають `503`. Це потік для браузера: відкрийте
  `http://localhost:8000/auth/oauth/github/login` у браузері.

## 3. Огляд безпеки

| Загроза | Захист | Де |
|---------|--------|----|
| Крадіжка паролів з БД | Argon2id із сіллю, параметри в хеші, авто-перехешування | `core/security.py` |
| Підбір пароля / перебір акаунтів | rate limit (IP та IP+email), однакова відповідь на невірний email/пароль, «пустушка»-хеш | `core/rate_limit.py`, `AuthService` |
| Викрадення токена | короткий access, одноразовий refresh із ротацією, виявлення повторного використання, відкликання сесії | `AuthService`, `refresh_tokens` |
| Підробка JWT | зафіксований алгоритм, обов'язкові claims, перевірка `iss` і типу токена | `core/security.py` |
| Підвищення привілеїв | RBAC (`require_roles`), перевірка власності, роль з БД на кожен запит | `api/deps.py`, `core/permissions.py` |
| Mass Assignment | `extra="forbid"`, окремі схеми create/update, автор і студент з токена, аудит-тести | `schemas/`, `tests/test_mass_assignment.py` |
| CSRF (вхід через OAuth) | підписаний `state` + HttpOnly-cookie, перевірка збігу | `core/oauth_state.py` |
| CSRF (API) | токени в заголовку `Authorization`, без cookie-автентифікації; `text/plain` не сприймається як JSON | `api/deps.py` |
| XSS | лише JSON/файли, `nosniff`, CSP на JSON, перевірка типу й сигнатури файлів, відкинуте `html` з oEmbed | `core/middleware.py`, `services/storage.py` |
| SQL-ін'єкції | параметризовані запити ORM, білий список `sort_by`, `icontains(autoescape=True)` | `repositories/` |
| DoS великими тілами | ліміт `Content-Length` і потоку (413), окремий ліміт завантажень, ліміти до автентифікації | `BodySizeLimitMiddleware` |
| SSRF | запити лише на фіксовані ендпоінти YouTube/Vimeo/GitHub, allow-list хостів, без редиректів | `integrations/` |
| Host header injection | `TrustedHostMiddleware` (`ALLOWED_HOSTS`, у prod обов'язково явні) | `main.py` |
| Витік деталей помилок | генеричне 500 з кодом-посиланням, стектрейс лише в логах, валідація не повторює значення, Swagger вимкнено в prod, `DEBUG` у prod заборонено | `core/problem.py`, `ProdSettings` |
| Небезпечна конфігурація prod | fail-fast: дефолтні паролі/ключі, `DEBUG`, `*` у хостах/CORS, http-origin, вимкнені ліміти → застосунок не стартує | `core/config.py` |

**Відомі обмеження (чесно).** Лічильники rate limit і кеш oEmbed живуть у пам'яті процесу (при
кількох воркерах кожен має свої). Фонові задачі втрачаються при перезапуску процесу. Email під час
реєстрації за паролем не підтверджується. Файли зберігаються на локальному диску. Усе це свідомо
вирішується на етапі мікросервісів (див. розділ 6).

## 4. Rate limiting і ліміти розміру

| Параметр | За замовчуванням | Дія |
|----------|------------------|-----|
| `RATE_LIMIT_AUTH_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | 10 / 60 с | запити до `/auth/*` (крім `/me`) з однієї IP → `429` + `Retry-After` |
| `RATE_LIMIT_LOGIN_ATTEMPTS` | 5 / 60 с | спроби входу для пари (IP, email) |
| `TRUSTED_PROXY_COUNT` | 0 | скільки проксі довіряємо в `X-Forwarded-For` (0 = ігнорувати заголовок) |
| `MAX_REQUEST_BODY_KB` | 1024 | максимум для JSON-запитів → `413` |
| `MAX_UPLOAD_SIZE_MB` | 50 | максимум файлу; ліміт запиту = файл + 1 МБ запасу на multipart |

## 5. Запуск

**Локально:**

```bash
git clone <repo-url> && cd online-learning-platform
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
docker compose up -d db
alembic upgrade head
python -m scripts.seed                                  # тестові користувачі, пароль Password123!
uvicorn app.main:app --reload --no-server-header        # http://localhost:8000/docs
pytest -v                                               # окрема тестова БД створюється сама
```

**У контейнері** (застосунок + БД): `docker compose --profile app up --build`.

**Production:** задайте `ENVIRONMENT=prod` і секрети через змінні середовища або `.env.prod`
(зразок — `.env.prod.example`); застосунок відмовиться стартувати з небезпечною конфігурацією.
Запускайте за reverse-proxy з TLS і вкажіть `TRUSTED_PROXY_COUNT`.

## 6. Готовність до поділу на мікросервіси (семестр 8)

**Запропоновані межі сервісів** (кожен — власна БД, власні міграції):

| Сервіс | Відповідальність | Вже готові шматки |
|--------|------------------|-------------------|
| Identity | користувачі, паролі, OAuth, сесії, ролі | `AuthService`, `OAuthService`, `UserService`, `refresh_tokens` |
| Catalog | курси, уроки, видимість | `CourseService`, `LessonService`, `core/permissions.py` |
| Enrollment | записи на курси, прогрес, тести | `EnrollmentService`, моделі `Progress`, `Quiz*` |
| Media | завантаження й віддача файлів | `FileStorage`, `/lessons/{id}/material` |
| Notifications | сповіщення, метадані відео | `app/tasks/*`, клієнт oEmbed |

**Що замінити при розділенні:**

| Зараз (моноліт) | Далі (мікросервіси) |
|-----------------|---------------------|
| одна БД, зовнішні ключі між доменами | БД на сервіс; посилання за `id` без FK, узгодженість через події |
| HS256 JWT з одним секретом | RS256/EdDSA: Identity підписує, інші перевіряють за JWKS (без спільного секрета) |
| перевірка сесії в БД на кожен запит | короткі токени + перевірка підпису; відкликання — через подію/кеш |
| `rate_limiter` та TTL-кеш у пам'яті | Redis (інтерфейс `hit()` / `get()`/`set()` не змінюється) |
| `BackgroundTasks` | черга повідомлень (Redis Streams, RabbitMQ) + воркери; задачі вже ізольовані в `app/tasks` |
| `FileStorage` на диску | S3/MinIO (клас — єдина точка доступу) |
| виклики сервісів між собою в процесі | HTTP/gRPC-клієнти та події (`course.published`, `enrollment.created`) |
| один Swagger | API Gateway (маршрутизація, TLS, загальний rate limit, агрегація OpenAPI) |

Готові «заготовки» цього: шари `router → service → repository`; сервіси залежать від
інтерфейсів репозиторіїв, а не від HTTP; політики доступу — чисті функції; помилки доменні
(`AppError`), не HTTP; конфіг через змінні середовища; `Dockerfile` без root; `/health` для
readiness-проб; єдиний формат помилок RFC 7807, який легко зберегти між сервісами.
