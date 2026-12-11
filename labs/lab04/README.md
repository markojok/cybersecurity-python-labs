# Лабораторна робота №4 — NVD API, аналіз CVE та автоматизоване тестування

Програма за ідентифікатором **CVE** отримує відомості з **NVD CVE API 2.0** або читає
синтетичну відповідь з локального UTF-8 JSON-файла. Вона перевіряє структуру, вибирає
оцінку **CVSS v3.1**, застосовує правило варіанта та виводить один JSON-об’єкт у `stdout`.
Діагностика іде в `stderr`. Ключі доступу, заголовки, тіла помилкових відповідей і повний
текст мережевих винятків не виводяться.

## Вимоги й встановлення

З кореня репозиторію `cybersecurity-python-labs`, у активованому `.venv`, Python 3.12+:

```powershell
pip install requests==2.32.5 pytest==8.4.2 ruff==0.17.3
```

Приклади Requests розраховані на Requests 2.x. Залежності також зафіксовані в спільному
`requirements.txt`. Справжні ключі не записуються у файли проєкту. Для NVD можна використати
змінну середовища `NVD_API_KEY`; відсутнє, порожнє або заповнене лише пробілами значення
означає запуск без ключа. Непорожнє значення обрізається по краях і передається в HTTP-заголовку
`apiKey`, не в URL і не в параметрах запиту.

## Варіант

Номер імпортується з `shared.student.VARIANT_NUMBER`. Має бути ціле число `1..15`, не `bool`.
Окремого CLI-параметра для зміни варіанта немає.

**Варіант 5.** За умови

```text
score >= 7.0  AND  cvssData.confidentialityImpact == "HIGH"
```

у тій самій вибраній оцінці `metrics.cvssMetricV31` формується `decision="review"`;
інші достатні дані дають `decision="other"`.

- `not_found` — запису немає; усі поля даних запису `null`, крім `cve_id`, `variant`, `rule`.
- `rejected` — `vulnStatus="Rejected"`; статус і опис збережені, оцінки не аналізуються.
- `insufficient_data` — статус відсутній, немає оцінки v3.1 або відсутнє поле варіанта.
- `other` — даних достатньо, але обидві/необхідні умови правила не виконані. Точніше, `review`
  потребує виконання обох умов; `other` означає, що жодна не обов’язково поодинці, а поєднання
  умов не виконане.
- `review` — поєднання `score` і `observed` задовольняє правило варіанта. Це не готовий
  пріоритет усунення вразливості в реальній системі.

Правило варіанта 5 у звіті:

```json
{"threshold": 7.0, "field": "confidentialityImpact", "expected": "HIGH"}
```

Оцінку не перераховують з вектора. Вибирається перший `type="Primary"`, якщо він є, інакше
перший елемент `cvssMetricV31`. Інші версії CVSS, інші джерела й інші поля не аналізуються.

## Формат звіту

Завжди присутні ключі:

```text
cve_id       запитаний CVE
variant      номер варіанта
description  перший непорожній англійський опис або null
vuln_status  vulnStatus NVD або null
cvss_version cvssData.version або null
score        вибраний baseScore (0..10) або null
score_source source вибраної оцінки або null
vector       cvssData.vectorString або null
rule         {threshold, field, expected}
observed     значення rule.field у вибраній оцінці або null
decision     not_found | rejected | insufficient_data | review | other
```

## Команди

Локальний режим (без мережевих запитів; `--cve` обов’язковий і повинен збігатися з `cve.id`):

```powershell
python -m labs.lab04.main `
  --cve CVE-2099-10001 `
  --input labs/lab04/data/nvd_sample.json
```

Для спільного синтетичного запису при `VARIANT_NUMBER=1` очікується `decision="review"`.
При `VARIANT_NUMBER=5` правило варіанта 5 перевіряється окремими тестами; спільний запис
при `field="confidentialityImpact"` має `observed="HIGH"`, `score=9.8`, а отже `decision="review"`
(при умові `score >= 7.0`).

Для вашого варіанта запуск з синтетичним файлом працює лише якщо в файлі є поле потрібного
варіанта; спільний `nvd_sample.json` не має вигадувати відсутні дані.

Онлайн-режим одного поодинокого запиту:

```powershell
python -m labs.lab04.main --cve CVE-2021-44228
```

Перед цим ознайомтеся з правилами використання NVD API. Не запускайте пакетне завантаження
чи циклічне опитування. Якщо сервіс недоступний або обмежує запити, зафіксуйте причину й
покажіть локальний режим. Автоматичних повторів, завантаження посилань із CVE, перевірки
вразливих систем і перерахунку CVSS немає.

### Коди завершення

- `0` — звіт сформовано, зокрема `not_found`, `rejected`, `insufficient_data`;
- `1` — помилка отримання, читання, JSON, перевірки даних, HTTP, мережі;
- `2` — неправильні аргументи (`argparse`) або неправильний `VARIANT_NUMBER`.

### Запит

- `GET https://services.nvd.nist.gov/rest/json/cves/2.0`
- `params={"cveId": cve_id}`
- `headers={"Accept": "application/json"}` (+ `apiKey`, якщо задано)
- `timeout=(3.05, 10)`
- `allow_redirects=False`
- потрібний статус `200`, потрібний виклик `raise_for_status()`, JSON має бути об’єктом.

## Тести й стиль

```powershell
python -m pytest labs/lab04/tests -q
python -m pytest labs/lab04/tests -q -v
ruff check labs/lab04
ruff format --check labs/lab04
```

Тести повністю офлайн, не залежать один від одного, не використовують справжній `NVD_API_KEY`,
не виконують реальних HTTP-запитів. Автоматична фікстура `isolated_environment`
(`tests/conftest.py`) видаляє `NVD_API_KEY` і забороняє `requests.sessions.Session.request`.
Клієнтські тести підміняють `api_client.requests.get`; CLI-тести — `api_client.fetch_response`
або `load_response`. Очікування задаються явно. Синтетичні дані додані до Git; `.pytest_cache/`,
`__pycache__/`, `.venv/`, `.pytest_cache`, звіти помилок і справжні секрети — ні.
