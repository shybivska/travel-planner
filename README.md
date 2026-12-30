# Планувальник подорожей

Веб-орієнтована інформаційна система предиктивного планування туристичних
подорожей та оптимізації бюджету (курсова робота).

**Репозиторій:** https://github.com/shybivska/travel-planner

**Стек:** FastAPI, SQLAlchemy, PostgreSQL; JavaScript без фреймворків,
Chart.js, Vite.

## Структура

```
travel-planner/
├── backend/
│   ├── app/
│   │   ├── main.py        # застосунок FastAPI, CORS
│   │   ├── security.py    # хеші паролів і JWT
│   │   ├── make_moderator.py  # консольна команда
│   │   ├── errors.py      # повідомлення про помилки
│   │   ├── config.py      # читання .env
│   │   ├── database.py    # підключення до PostgreSQL
│   │   ├── routers/       # HTTP-ендпоінти
│   │   ├── models/        # таблиці (SQLAlchemy)
│   │   ├── assets/fonts/  # шрифт DejaVu для PDF
│   │   ├── seed/          # вигадані тестові дані
│   │   ├── schemas/       # схеми відповідей (Pydantic)
│   │   └── services/      # бізнес-логіка
│   ├── migrations/        # міграції Alembic
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── docs/
│   ├── database.md        # ER-діаграма та опис таблиць
│   ├── model.md           # прогноз цін і оптимізація бюджету
│   └── external_api.md    # погода, курс валют, Telegram, живі ціни
└── frontend/
    ├── index.html
    ├── styles.css         # вигляд, анімації, друк
    ├── vite.config.js     # порт 5173, передавання /api на бекенд
    ├── tests/             # тести списків
    └── js/
        ├── app.js         # переходи між екранами
        ├── api.js         # запити, токен, помилки
        ├── components.js  # спільні елементи інтерфейсу
        ├── charts.js      # графіки Chart.js
        ├── labels.js      # підписи (даних тут немає)
        ├── lists.js       # правила пошуку, фільтрів і сортування
        ├── listtools.js   # поля пошуку над списками
        ├── tours.js       # блок і вікно екскурсії
        ├── photos.js      # завантаження й перегляд фото
        └── screens/       # вхід, подорожі, пошук напрямку, варіанти, план, ціни, витрати, гід, модерація
```

## Вимоги

Python 3.11+, Node.js 20.19+ або 22.12+, PostgreSQL, Git.

## Запуск (Windows, Command Prompt)

Завантажте проєкт і перейдіть у його папку:

```bat
git clone https://github.com/shybivska/travel-planner.git
cd travel-planner
```

Команди нижче виконуються з кореня проєкту.

### 1. База даних

Один раз створіть базу (номер версії в шляху замініть на свій):

```bat
"C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -h localhost -c "CREATE DATABASE travel_planner;"
```

### 2. Бекенд

Перший запуск:

```bat
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

У файлі `backend\.env` впишіть свій пароль у `DB_PASSWORD`, а в `SECRET_KEY`
випадковий рядок, який виведе команда:

```bat
python -c "import secrets; print(secrets.token_hex(32))"
```

Якщо `.env` уже існує, команду `copy` не виконуйте.

Таблиці й тестові дані (вигадані), з активованим `.venv` у папці `backend`:

```bat
alembic upgrade head
python -m app.seed
```

Щоразу:

```bat
cd backend
.venv\Scripts\activate
uvicorn app.main:app --reload
```

- перевірка стану: http://127.0.0.1:8000/api/health
- документація API: http://127.0.0.1:8000/docs

### 3. Фронтенд (другий термінал)

```bat
cd frontend
npm ci
npm run dev
```

`npm ci` потрібна лише першого разу й після оновлення бібліотек: вона ставить
точні версії з `package-lock.json`. Версії для бекенду задано в
`requirements.txt`.

Відкрийте http://localhost:5173. Файли `index.html` напряму не відкривайте:
сайт працює лише через `npm run dev`.

Сайт надсилає всі запити, зокрема фото, PDF і CSV, на відносний шлях `/api`.
Vite передає їх на бекенд `http://127.0.0.1:8000` (`proxy` у
`frontend/vite.config.js`), тому бекенд має працювати саме на цьому порту.

## Доступ з інтернету (VS Code Port Forwarding)

Назовні відкривається лише порт 5173. Порт 8000 відкривати не потрібно.

1. Запустіть бекенд і фронтенд, як описано вище.
2. У VS Code відкрийте панель **Ports** (View → Open View → Ports), натисніть
   **Forward a Port**, введіть `5173` і увійдіть через GitHub або Microsoft.
3. Скопіюйте адресу з колонки **Forwarded Address**, вона має вигляд
   `https://...-5173....devtunnels.ms`.
4. Спочатку адреса приватна: відкрити її можна лише з вашим обліковим записом.
   Щоб сайт побачили інші, натисніть правою кнопкою на порт → **Port
   Visibility** → **Public**.

Під час першого відкриття може з'явитися попередження від Microsoft:
натисніть **Continue**. Адреса діє, доки працюють комп'ютер, VS Code та обидва
сервери.

Публічну адресу може відкрити кожен, хто її має: зареєструватися, змінювати
дані й витрачати місячний ліміт SerpApi. Після показу приберіть порт
(**Stop Forwarding Port**) або поверніть **Private**.

## Ролі та модератор

Під час реєстрації обирають «Користувач» або «Гід». Гід може додавати
екскурсії лише після підтвердження модератором, а кожна нова чи змінена
екскурсія чекає на перевірку.

Модератор один. Зареєструйте для нього звичайний акаунт («Користувач»), потім у
папці `backend` з активованим `.venv`:

```bat
python -m app.make_moderator email@example.com
```

Щоб передати роль іншому акаунту, додайте `--replace`.

Після оновлення коду виконайте в папці `backend`
`pip install -r requirements.txt` і `alembic upgrade head`.

### Сповіщення в Telegram (необов'язково)

1. У Telegram створіть бота через `@BotFather` і отримайте токен.
2. Впишіть його в `backend\.env`: `TELEGRAM_BOT_TOKEN=...`
3. Напишіть своєму боту `/start`.
4. У папці `backend` з активованим `.venv` виконайте:
   ```bat
   python -m app.telegram_chat_id
   ```
5. Додайте показаний рядок `TELEGRAM_CHAT_ID=...` у `backend\.env` і
   перезапустіть бекенд.

Токен нікому не показуйте й не комітьте. Якщо він потрапив до сторонніх,
замініть його в `@BotFather` командою `/revoke`.

### Фото екскурсій

Гід може додати до збереженої екскурсії до 5 фото (JPG, PNG, WebP, до 5 МБ).
Вони зберігаються в `backend\uploads`; модератор бачить їх під час перевірки,
користувачі: після схвалення екскурсії.

## Можливості сайту

| Екран | Що робить |
|---|---|
| Вхід і реєстрація | JWT; у браузері зберігається лише токен, не пароль |
| Подорожі | створення, зміна, видалення; пошук, фільтр і сортування |
| Куди поїхати? | підбір напрямку за типом відпочинку, датами й бюджетом |
| Варіанти | економний, збалансований, комфортний; мінімальна сума, якщо бюджету замало |
| План | склад і бюджет, прогноз цін, валюта, погода, завантаження PDF |
| Живі ціни | порівняння з планом; ціни запитуються під час відкриття сторінки, якщо немає свіжих у кеші |
| Екскурсії напрямку | на екранах варіантів і плану; пошук, фільтр і сортування; вікно з описом і фото, «Додати в план» / «Прибрати з плану» |
| Витрати | додавання, зміна, видалення; пошук, фільтр і сортування; план/факт; завантаження CSV |
| Екскурсії (гід) | додавання, зміна, видалення власних; пошук, фільтр і сортування; статус і причина відхилення |
| Модерація (модератор) | схвалення й відхилення гідів та екскурсій |

### Звіти

- **PDF** (екран «План»): склад плану, діаграма бюджету, «план/факт», прогноз
  ціни за днем бронювання. Прогнозу немає, якщо подорож уже почалася.
- **CSV** (екран «Витрати»): усі витрати подорожі, незалежно від фільтра.
  Файл у UTF-8 із BOM, роздільником «;» і десятковою комою, тому Excel з
  українськими налаштуваннями відкриває його подвійним клацанням.

## API

| Метод і адреса | Призначення | Вхід |
|---|---|---|
| `POST /api/auth/register`, `POST /api/auth/login` | реєстрація, отримання токена | ні |
| `GET /api/auth/me` | поточний користувач | так |
| `GET /api/destinations`, `/api/destinations/{id}` | напрямки | ні |
| `GET /api/interests` | інтереси | ні |
| `GET /api/destinations/{id}/transport`, `accommodations`, `food`, `activities` | варіанти для напрямку | ні |
| `GET /api/transport/{id}/price-history`, `/api/accommodations/{id}/price-history` | історія цін | ні |
| `/api/trips`, `/api/trips/{id}` | створення, перегляд, зміна, видалення подорожей | так |
| `/api/trips/{id}/expenses`, `.../{expense_id}` | те саме для витрат | так |
| `GET /api/trips/{id}/report.pdf` | звіт про подорож | так |
| `GET /api/trips/{id}/expenses.csv` | витрати для Excel | так |
| `GET /api/transport/{id}/forecast`, `/api/accommodations/{id}/forecast` | прогноз ціни з похибкою | ні |
| `POST /api/suggestions` | напрямки в межах бюджету («Куди поїхати?») | так |
| `POST /api/trips/{id}/optimize` | три варіанти в межах бюджету | так |
| `PUT`, `GET`, `DELETE /api/trips/{id}/items` | збереження обраного варіанта | так |
| `GET /api/trips/{id}/price-curve` | прогноз ціни плану за днем бронювання | так |
| `GET /api/trips/{id}/weather` | погода на дати подорожі | так |
| `GET /api/trips/{id}/prices` | порівняння цін із кешу та бази | так |
| `POST /api/trips/{id}/prices/live` | живі ціни; без свіжого кешу витрачає ліміт SerpApi | так |
| `GET /api/currency/rates`, `/api/currency/convert` | курс НБУ | ні |
| `GET /api/guide/tours` | свої екскурсії | гід |
| `POST /api/guide/tours`, `PUT`, `DELETE .../{id}` | зміна своїх екскурсій | схвалений гід |
| `POST /api/guide/tours/{id}/photos`, `DELETE .../photos/{photo_id}` | фото своєї екскурсії (тіло запиту: файл) | схвалений гід |
| `GET /api/trips/{id}/tours` | екскурсії напрямку з описом, фото, гідом | так |
| `POST`, `DELETE /api/trips/{id}/tours/{activity_id}` | додати в план чи прибрати | так |
| `GET /api/photos/{id}` | фото, якщо є право його бачити | так |
| `GET /api/moderation/guides`, `/api/moderation/tours` | списки за статусом | модератор |
| `POST /api/moderation/guides/{id}`, `/api/moderation/tours/{id}` | схвалити або відхилити з причиною | модератор |

Модель прогнозу й оптимізації: [docs/model.md](docs/model.md).
Точність прогнозу: `python -m app.forecast_report` (з папки `backend`).

## Зовнішні дані

[Weather data by Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
Курс валют: Національний банк України. Докладніше:
[docs/external_api.md](docs/external_api.md). Без інтернету застосунок працює,
лише погода й курс недоступні.

Живі ціни (необов'язково): додайте `SERPAPI_KEY=...` у `backend\.env` і
перезапустіть бекенд. Без ключа показуються тестові дані.

## Тести

Потрібна запущена PostgreSQL зі створеними таблицями; тести не залишають даних.

```bat
cd backend
.venv\Scripts\activate
pytest
```

Тести пошуку й сортування (база не потрібна):

```bat
cd frontend
npm test
```
