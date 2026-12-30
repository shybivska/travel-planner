# База даних

СУБД: PostgreSQL. Моделі: SQLAlchemy (`backend/app/models`), міграції: Alembic
(`backend/migrations`). Усі грошові поля мають тип `NUMERIC`, валюта: гривня.

## ER-діаграма

```mermaid
erDiagram
    ground_legs {
        int id PK
        varchar city
        varchar kind
        numeric price
        int duration_minutes
    }
    live_price_cache {
        varchar key PK
        varchar engine
        json offers
        json price_history "минулі ціни перельоту"
        timestamptz fetched_at
    }
    serpapi_requests {
        int id PK
        varchar engine
        timestamptz created_at
    }
    users ||--o{ trips : "створює"
    destinations ||--o{ trips : "є метою"
    destinations ||--o{ transport_options : "має"
    destinations ||--o{ accommodations : "має"
    destinations ||--o{ food_options : "має"
    destinations ||--o{ activities : "має"
    users |o--o{ activities : "веде (гід)"
    activities ||--o{ activity_photos : "має"
    activities ||--o{ bookings : "бронюють"
    users ||--o{ bookings : "мандрівник або гід"
    bookings ||--o{ booking_messages : "листування"
    users ||--o{ booking_messages : "пише"
    bookings ||--o{ notifications : "про неї"
    users ||--o{ notifications : "отримує"
    transport_options |o--o{ price_history : "історія цін"
    accommodations |o--o{ price_history : "історія цін"
    trips ||--o{ trip_items : "складається з"
    trips ||--o{ expenses : "має витрати"
    transport_options |o--o{ trip_items : "обрано"
    accommodations |o--o{ trip_items : "обрано"
    food_options |o--o{ trip_items : "обрано"
    activities |o--o{ trip_items : "обрано"

    users {
        int id PK
        varchar email UK
        varchar password_hash
        varchar full_name "необовʼязкове"
        timestamptz created_at
        varchar role "user, guide, moderator"
        varchar guide_status "лише для гідів"
        varchar reject_reason
    }
    destinations {
        int id PK
        varchar name "унікальне разом з country"
        varchar country
        varchar kind "sea, mountains, city"
        text description
        numeric latitude "для погоди"
        numeric longitude
        smallint[] season_months "1..12"
        varchar safety_level "unchecked, safe, caution, dangerous"
        varchar safety_source "посилання"
        date safety_checked_on
    }
    transport_options {
        int id PK
        int destination_id FK
        varchar origin
        varchar kind "plane, train, bus"
        varchar provider
        varchar transfer_city "лише для літака"
        varchar transfer_kind "bus, train"
        numeric base_price
        int duration_minutes
        numeric comfort
    }
    accommodations {
        int id PK
        int destination_id FK
        varchar name
        varchar kind "hostel, apartment, hotel"
        numeric price_per_night
        int capacity
        numeric rating
    }
    food_options {
        int id PK
        int destination_id FK
        varchar level "economy, standard, premium"
        numeric price_per_day
        numeric rating
    }
    activities {
        int id PK
        int destination_id FK
        varchar name
        varchar category
        numeric price
        int duration_hours
        numeric rating
        smallint[] season_months "1..12"
        text description
        int guide_id FK "порожньо для тестових даних"
        varchar status "pending, approved, rejected"
        varchar reject_reason
        int revision
        timestamptz deleted_at
    }
    activity_photos {
        int id PK
        int activity_id FK
        varchar filename UK "випадкове імʼя файлу"
        boolean approved "бачив і схвалив модератор"
    }
    bookings {
        int id PK
        int activity_id FK
        int user_id FK "мандрівник"
        int guide_id FK
        varchar tour_name "на момент заявки"
        numeric price "за особу, на момент заявки"
        date visit_date
        int people
        varchar status "pending, confirmed, rejected"
        timestamptz created_at
    }
    booking_messages {
        int id PK
        int booking_id FK
        int author_id FK
        varchar text
        timestamptz created_at
    }
    notifications {
        int id PK
        int user_id FK "кому"
        int booking_id FK
        varchar kind "request, confirmed, rejected, message"
        timestamptz created_at
        timestamptz read_at "порожньо, поки не прочитано"
    }
    price_history {
        int id PK
        int transport_option_id FK "або житло"
        int accommodation_id FK "або транспорт"
        date travel_date
        date booking_date
        numeric price
    }
    trips {
        int id PK
        int user_id FK
        int destination_id FK
        varchar title
        date start_date
        date end_date
        int people
        numeric budget
        json interests
        varchar plan_variant
        timestamptz created_at
    }
    trip_items {
        int id PK
        int trip_id FK
        varchar category
        int transport_option_id FK "рівно одне з чотирьох"
        int accommodation_id FK
        int food_option_id FK
        int activity_id FK
        int quantity
        numeric unit_price
        varchar name "назва екскурсії при збереженні"
        boolean manual "додано вручну"
        numeric live_price "реальна частина unit_price"
        float price_factor "k калібрування"
        varchar price_note "звідки реальна ціна"
    }
    expenses {
        int id PK
        int trip_id FK
        varchar category
        numeric amount
        date spent_on
        varchar note "необовʼязкове"
    }
```

## Опис таблиць

| Таблиця | Призначення | Основні правила |
|---|---|---|
| `users` | Облікові записи. Пароль зберігається лише як хеш | email унікальний і в нижньому регістрі; `guide_status` є лише в гіда; модератор не більше одного |
| `destinations` | Напрямки подорожей; `kind` визначає характер сезонності | пара «назва + країна» унікальна; рівень безпеки, крім `unchecked`, неможливий без джерела й дати |
| `transport_options` | Маршрути зі Львова; `base_price` і `duration_minutes` за весь маршрут, ціна туди й назад на особу | літак лише з пересадкою в Кракові, Жешуві чи Варшаві; ціна ≥ 0, тривалість > 0, комфорт 1–5 |
| `accommodations` | Житло; ціна за номер за ніч, `capacity` осіб у номері | ціна ≥ 0, місткість > 0, рейтинг 1–5 |
| `food_options` | Три рівні харчування в кожному напрямку; ціна за день на особу | один запис на рівень, ціна ≥ 0 |
| `activities` | Розваги з категорією, що відповідає інтересам користувача | ціна ≥ 0, ціна за особу; назва унікальна в межах напрямку й гіда серед не видалених |
| `bookings` | Заявки мандрівників на екскурсії гідів, без оплати | людей 1–20; гід не бронює сам у себе; одна невідхилена заявка на екскурсію й дату |
| `booking_messages` | Листування в заявці | до 1000 символів |
| `notifications` | Сповіщення на сайті | прочитані, щойно отримувач відкрив заявку |
| `price_history` | Ціна на дату поїздки залежно від дати бронювання; дані для прогнозу | посилається або на транспорт, або на житло; бронювання не пізніше поїздки |
| `trips` | Подорож користувача з параметрами та бюджетом | повернення не раніше виїзду, людей > 0, бюджет ≥ 0 |
| `trip_items` | Обрані складові подорожі з ціною на момент збереження | рівно одне посилання, що відповідає `category`; 0 ≤ `live_price` ≤ `unit_price` |
| `expenses` | Фактичні витрати для порівняння з планом | сума ≥ 0 |
| `ground_legs` | Дорога зі Львова до Кракова, Жешува, Варшави (тестові ціни) | одна на місто й вид транспорту |
| `live_price_cache` | Кеш відповідей SerpApi (пропозиції та історія цін в EUR) | ключ: хеш параметрів без API-ключа |
| `serpapi_requests` | Облік запитів для місячного ліміту | лише дата й тип пошуку |

## Видалення пов'язаних записів

- Видалення користувача видаляє його подорожі, а подорожі: складові й витрати.
  Також видаляються його заявки (і як мандрівника, і як гіда) з листуванням.
- Напрямок або варіант, використаний у збереженій подорожі, видалити не можна.
- Видалення невикористаного напрямку видаляє його варіанти та історію цін.

## Ролі та модерація

| Роль | Звідки | Що може понад звичайного користувача |
|---|---|---|
| `user` | реєстрація | – |
| `guide` | реєстрація; `pending` до рішення модератора | після схвалення: свої екскурсії |
| `moderator` | лише консольна команда, один на систему | схвалює чи відхиляє гідів та екскурсії; задає рівень безпеки напрямків |

```mermaid
stateDiagram-v2
    [*] --> pending: нова екскурсія
    pending --> approved: схвалено
    pending --> rejected: відхилено з причиною
    approved --> pending: гід змінив
    rejected --> pending: гід змінив
    approved --> rejected: модератор відкликав
    rejected --> approved: модератор переглянув
```

У плани й публічний каталог потрапляють лише екскурсії, які не видалені, мають
`status = approved` і або не належать гіду, або його `guide_status = approved`.

- Видалення гідом лише ставить `deleted_at`: збережені плани не ламаються.
- Збережений план тримає назву та ціну на момент збереження, тому
  неперевірені зміни гіда в ньому не з'являються.
- `revision` росте з кожною зміною. Модератор надсилає номер переглянутої
  версії; якщо гід її вже змінив, рішення відхиляється (409).

## Сезон і безпека

- `season_months` напрямків і тестових розваг задано в `backend/app/seed/catalog.py`
  (припущення); для своєї екскурсії місяці обирає гід. Усі 12 означають «цілий рік».
- `safety_level` після створення бази `unchecked` («не перевірено»). Seed його не
  змінює й не вигадує: рівень вводить лише модератор з посиланням на офіційне
  джерело й датою перевірки.
- Повернення до `unchecked` стирає джерело й дату.

## Фото екскурсій

Гід додає до своєї екскурсії до 5 фото (JPG, PNG, WebP, до 5 МБ кожне). Файли
лежать у `backend/uploads` (не в Git і не роздаються напряму), у базі: лише
випадкове ім'я.

| Перевірка | Як виконано |
|---|---|
| Права | завантажує й видаляє лише власник, схвалений гід; перевірка до читання файлу |
| Розмір | тіло запиту читається частинами й обривається після 5 МБ (413); не більше 40 Мпікс |
| Тип | за вмістом: Pillow декодує зображення; назва файлу й `Content-Type` ігноруються (415) |
| Безпека вмісту | картинка записується наново без EXIF (зокрема GPS) та дописаних даних |
| Кількість | рядок екскурсії блокується, тому паралельні запити не обходять ліміт (409) |

Додавання чи видалення фото повертає екскурсію на перевірку.

| Хто | Які фото бачить (`GET /api/photos/{id}`) |
|---|---|
| гід | усі фото своїх екскурсій |
| модератор | усі фото екскурсій |
| користувач | схвалені фото опублікованих екскурсій; відкликаних: лише якщо вони в його плані |

Відхилення екскурсії чи гіда ховає фото з планів. Видалення фото або всієї
екскурсії видаляє й файли. Резервна копія бази фото не містить: папку
`backend/uploads` копіюють окремо.

## Заявки на екскурсії

```mermaid
stateDiagram-v2
    [*] --> pending: мандрівник надіслав
    pending --> confirmed: гід підтвердив
    pending --> rejected: гід відхилив
```

- Бронюють лише опубліковані екскурсії гідів: від сьогодні до двох років наперед,
  у місяці, коли екскурсія проводиться. Вікно екскурсії додатково обмежує дату
  межами подорожі.
- Заявку й листування бачать лише мандрівник і гід. Для інших, зокрема для
  модератора, відповідь 404. Email співрозмовника не показується.
- Рішення приймає лише схвалений гід і лише один раз (потім 409). Підтвердити
  заявку з минулою датою не можна. Писати можна за будь-якого статусу.
- Нова заявка, рішення й повідомлення створюють сповіщення іншому учаснику.
- Браузер раз на 10 с запитує лише повідомлення з `id` більшим за останнє
  показане (`?after=`). Під час надсилання рядок заявки блокується, тому `id`
  зростають у порядку появи й жодне повідомлення не пропускається. У прихованій
  вкладці опитування зупиняється.

## Зміна плану вручну

`POST` і `DELETE /api/trips/{id}/tours/{activity_id}` додають екскурсію в
збережений план або прибирають її. Додати можна лише опубліковану екскурсію
цього напрямку, яка вміщується в залишок бюджету (інакше 409 із сумою, якої
бракує). Ціна: за особу з округленням угору, кількість: усі учасники.
Додане позначається `manual` і зникає, коли обирають варіант наново або
змінюють дати, людей чи напрямок подорожі.

## Тестові дані

Усі дані **вигадані** й не відображають реальних цін, перевізників чи рейсів.
Місто виїзду: Львів.

### Авіамаршрути

Повітряний простір України закритий для цивільної авіації, тому прямих рейсів
немає. Кожен авіамаршрут складається з двох ділянок: автобус або поїзд зі
Львова до Кракова, Жешува чи Варшави, далі літак.

- ціна = наземна ділянка + авіаквиток (туди й назад на особу);
- тривалість = наземна ділянка з кордоном + 180 хв на пересадку + політ.

Складові задано в `backend/app/seed/catalog.py`, у базі зберігається повна
ціна й тривалість, а також місто та вид транспорту пересадки.

Обсяг: 18 напрямків (море: 6, гори: 4, міста: 8),
47 варіантів транспорту, 54 варіанти житла, 54 варіанти харчування, 72 розваги,
52 520 записів історії цін.

Історія цін: 104 тижневі дати поїздок (23.12.2024 – 14.12.2026), для кожної
5 термінів бронювання (за 3, 14, 30, 60, 90 днів).

Ціна генерується за формулою

$$P(d, l) = B \cdot S(d) \cdot L(l) \cdot T(d) \cdot (1 + \varepsilon)$$

$$S(d) = 1 + A\cos\frac{2\pi\,(\mathrm{doy}(d) - d_{peak})}{365{,}25},\qquad
L(l) = 1 + k\,e^{-l/\tau},\qquad
T(d) = 1 + g\,\frac{d - d_0}{365{,}25}$$

| Позначення | Зміст | Значення |
|---|---|---|
| $d$ | дата поїздки | |
| $l$ | за скільки днів заброньовано | 3–90 |
| $B$ | базова ціна варіанта | з довідника |
| $A$ | амплітуда сезонності (житло) | море 0,35; гори 0,30; місто 0,15 |
| $d_{peak}$ | день року з піковою ціною | море 205; гори 15; місто 170 |
| $\mathrm{doy}(d)$ | номер дня в році | 1–366 |
| $k$, $\tau$ | націнка за пізнє бронювання та її спадання | 0,35; 20 днів |
| $g$, $d_0$ | річне подорожчання та початок історії | 0,08; 23.12.2024 |
| $\varepsilon$ | випадкові коливання $N(0, \sigma^2)$, обрізані до $\pm3\sigma$ | $\sigma = 0{,}03$ |

Для транспорту амплітуда $A$ множиться на 0,6.

Це формула **генерації** даних. Модель прогнозу окрема
([model.md](model.md)): вона відновлює залежності з історії.
