# Лабораторна робота №3. Прикладні бібліотеки Python для побудови веб-застосунків

**Варіант 5:** облік спрацювань засобів захисту.

## 1. Предметна область

Сервіс зберігає підсумки спрацювань засобів захисту за навчальні інтервали.
Категорія визначає джерело спрацювання (`firewall`, `ids`, `antivirus`),
поле `value` — кількість подій у спостереженні (ціле число, не менше 0),
`status` — стан опрацювання запису (`new`, `in_progress`, `done`).

- Одиниця вимірювання: **події**.
- Поріг варіанта: **15 подій**.
- Таблиці: `categories` (один) і `records` (багато), зв'язок «один до багатьох».

Початкові дані: 3 категорії та 8 записів із `data/seed.json`.

## 2. Структура

```
labs/lab03/
├── __init__.py
├── main.py              # FastAPI-застосунок, /ping і /student
├── config.py            # шляхи, одиниця вимірювання, поріг
├── database.py          # з'єднання та ініціалізація схеми
├── schema.sql           # готова схема для варіантів 4–6
├── repository.py        # параметризовані SQL-операції
├── schemas.py           # Pydantic-моделі
├── seed.py              # початкове заповнення з JSON
├── routers/
│   ├── __init__.py
│   ├── categories.py
│   └── records.py
├── data/
│   ├── seed.json        # навчальні дані варіанта 5
│   └── lab3.sqlite3     # створюється програмою, не додається до Git
└── README.md
```

## 3. Встановлення та запуск

Команди виконуються з кореня репозиторію `cybersecurity-python-labs`.

```bash
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

# Створити таблиці (файл бази створюється автоматично)
python -m labs.lab03.database

# Заповнити базу початковими даними
python -m labs.lab03.seed

# Запустити API
uvicorn labs.lab03.main:app --reload --host 127.0.0.1 --port 8000
```

Swagger UI: <http://127.0.0.1:8000/docs>
OpenAPI-схема: <http://127.0.0.1:8000/openapi.json>

Повторний запуск `python -m labs.lab03.seed` не додає дублікатів: якщо база
непорожня, скрипт повідомляє про це й не змінює дані.

## 4. Маршрути

| Метод | Маршрут | Призначення | Успіх |
| --- | --- | --- | --- |
| GET | `/ping` | Перевірка доступності | 200 |
| GET | `/student` | ПІБ, група, варіант | 200 |
| GET | `/categories` | Список категорій | 200 |
| POST | `/categories` | Створити категорію | 201 |
| DELETE | `/categories/{category_id}` | Видалити порожню категорію | 204 |
| GET | `/records` | Список із фільтрами | 200 |
| GET | `/records/{record_id}` | Один запис | 200 |
| POST | `/records` | Створити запис | 201 |
| PUT | `/records/{record_id}` | Повна заміна полів | 200 |
| DELETE | `/records/{record_id}` | Видалити запис | 204 |
| POST | `/records/bulk` | Пакетне створення | 201 |

Параметри `GET /records`: `category_id`, `status`, `min_value`, `q`,
`limit` (1–100, типово 20), `offset` (>= 0, типово 0).

## 5. Приклади запитів

```bash
curl -i "http://127.0.0.1:8000/ping"
curl -i "http://127.0.0.1:8000/student"
curl -i "http://127.0.0.1:8000/categories"
curl -i "http://127.0.0.1:8000/records?category_id=1&status=new&limit=5&offset=0"
```

Створення запису:

```bash
curl -i -X POST "http://127.0.0.1:8000/records" \
  -H "Content-Type: application/json" \
  -d '{"code":"V05-TEST","title":"Навчальний підсумок","category_id":1,"value":7,"status":"new"}'
```

Пакетне створення:

```bash
curl -i -X POST "http://127.0.0.1:8000/records/bulk" \
  -H "Content-Type: application/json" \
  -d '[{"code":"V05-B01","title":"Пакетний запис 01","category_id":1,"value":4,"status":"new"},
       {"code":"V05-B02","title":"Пакетний запис 02","category_id":2,"value":5,"status":"new"}]'
```

## 6. Перевірка якості

```bash
ruff check labs/lab03
ruff format --check labs/lab03
```

## 7. Повторне створення бази

```bash
rm labs/lab03/data/lab3.sqlite3   # Windows: Remove-Item
python -m labs.lab03.seed
```
