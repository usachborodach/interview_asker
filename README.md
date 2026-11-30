# interview_asker

Сервис-«спрашиватель» вопросов для подготовки к собеседованиям.
Берёт случайный вопрос из локальных markdown-файлов и показывает ответ прямо в интерфейсе.

## Как это работает

- Вопросы и ответы лежат в директории `QANDA_DIR` (по умолчанию `/root/qanda/qanda`):
  по поддиректории на раздел, в ней по `.md`-файлу на вопрос:

  ```
  qanda/
    base/
      acid.md
      inode.md
    kubernetes/
      pod.md
  ```

- «main» — раздел `kubernetes` (`MAIN_SECTION` в `app/questions.py`),
  он питает `/`, `/api/random`, `/api/full-section`.
- Любой каталог `<name>` автоматически доступен как раздел:
  - HTML-страница: `/<name>` (например, `/base`)
  - вопросы из колоды: `/api/<name>/random` и `/api/<name>/back`
  - JSON-выгрузка: `/api/full-section/<name>`
- Файлы кешируются в памяти процесса: перечитываются только при изменении
  `mtime` или размера. БД не используется.
- UI рендерит ответ инлайн (markdown → HTML через `marked.js` на клиенте).

## Колода

Весь список вопросов раздела — это «колода»: он перемешивается один раз и
проходится по порядку, так что повторов внутри круга нет. Порядок и позиция
хранятся в сессии браузера (подписанная cookie, серверный стор не нужен).

- Кнопка **«⬅️ Назад»** (и `ArrowLeft`) возвращает к предыдущему вопросу —
  случайно пролистанный не теряется. На первом вопросе колоды кнопка не показывается.
- Прошли колоду до конца — она перемешивается заново (новый круг).
- Обновили файл-источник (`mtime`/размер изменились) — колода пересобирается,
  прогресс сбрасывается.
- API: `random` отдаёт следующий вопрос и `position`, `back` — предыдущий.

Дополнительно есть отдельная страница `/Drewz1312-ml` — справочник по ML/RAG
из файла `ML_HANDBOOK_PATH`. В `/api/full-section` его вопросы
**не попадают** — это независимый источник.

## Формат файла

Один файл — один вопрос. Первая непустая строка — заголовок с вопросом,
остальное — ответ в markdown:

```
# kubernetes. Что такое pod?
- под это объект, описывающий запуск контейнеров на ноде
- минимальная единица планирования
```

- Решётка и пробелы из заголовка обрезаются.
- Если заголовка нет, вопросом служит имя файла без расширения
  (`keepalived.md` → «keepalived», дефисы/подчёркивания → пробелы).
- `#` внутри текста (комментарии в коде) вопросом не становится —
  смотрим только первую непустую строку.
- В JSON к `question`/`answer` добавляются `id` (имя файла) и `category` (раздел).

## Требования

- Python 3.10+

## Установка

```bash
apt install python3.10-venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
deactivate
```

## Конфигурация `.env`

```bash
cp .env.example .env
```

Сгенерировать `SECRET_KEY`:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `SECRET_KEY` | `dev-key-change-in-production` | секрет Flask |
| `QANDA_DIR` | `/root/qanda/qanda` | директория с каталогами разделов (`base/`, `kubernetes/`, …) |
| `ML_HANDBOOK_PATH` | `/root/ML-AI-Engineer-Interview-Handbook/ultimate_ml_rag_300_interview_handbook.md` | справочник для `/Drewz1312-ml` |

## Наполнение

Просто положите `.md`-файлы в каталог раздела. Добавили `qanda/docker/pod.md` —
вопрос сразу в колоде; создали каталог `docker/` с файлами — раздел сразу доступен
по `/docker`. Перезапуск не нужен: первый запрос после правки перечитает файлы
по изменившемуся `mtime`.

Проверить из CLI:

```bash
flask --app wsgi list-sections           # перечислить разделы + число вопросов
flask --app wsgi count-questions         # основной раздел (kubernetes)
flask --app wsgi count-questions base    # только base
flask --app wsgi show-random             # случайный изо всех разделов
flask --app wsgi show-random base        # случайный из base
```

## Локальный запуск

```bash
python run.py    # http://0.0.0.0:8005
```

## Продакшен (systemd + nginx + gunicorn)

```bash
mkdir -p /var/log/interview_asker

ln -sf \
  /root/interview_asker/deploy/interview_asker.service \
  /etc/systemd/system/interview_asker.service
systemctl daemon-reload
systemctl enable --now interview_asker

ln -sf \
  /root/interview_asker/deploy/nginx.conf \
  /etc/nginx/sites-enabled/interview_asker
nginx -t && systemctl restart nginx

# logrotate
ln -sf /root/interview_asker/deploy/interview_asker.logrotate \
       /etc/logrotate.d/interview_asker
```

`interview_asker.service` читает `.env` через `EnvironmentFile=/root/interview_asker/.env` —
`QANDA_DIR` и `ML_HANDBOOK_PATH` достаточно положить туда же.

Gunicorn запускает 2 воркера. У каждого свой кеш в памяти; при изменении
файла оба увидят новый `mtime` на первом же запросе после правки. Рестарт не нужен.

## HTTP API

| Метод | Путь | Что отдаёт |
|---|---|---|
| `GET` | `/` | HTML, вопросы раздела `kubernetes` |
| `GET` | `/api/random` | следующий вопрос из колоды `kubernetes`: `{success, id, category, question, answer, position}` |
| `GET` | `/api/back` | предыдущий вопрос колоды `kubernetes` (на первом — остаётся на нём) |
| `GET` | `/api/full-section` | все из `kubernetes`: `[{id, category, question, answer}, …]` |
| `GET` | `/<section>` | HTML-страница раздела (каталог `<section>/` должен существовать) |
| `GET` | `/api/<section>/random` | следующий вопрос из колоды раздела |
| `GET` | `/api/<section>/back` | предыдущий вопрос из колоды раздела |
| `GET` | `/api/full-section/<section>` | полный JSON раздела (включая `Drewz1312-ml`) |
| `GET` | `/api/sections` | список разделов (включая `Drewz1312-ml`): `{success, sections: [{name, total, hash}, …]}` |
| `GET` | `/Drewz1312-ml` | HTML-страница ML/RAG-справочника |
| `GET` | `/api/ml/random` | следующий из колоды справочника: `{success, id, category, question, answer, position}` |
| `GET` | `/api/ml/back` | предыдущий из колоды справочника |

`/api/ml/random` и `/api/Drewz1312-ml/random` — одна и та же колода (общая позиция в сессии).

`hash` в `/api/sections` — детерминированный SHA-256 от содержимого раздела
(`id` + `category` + `question` + `answer`, отсортированные по имени файла).
Мобильному клиенту достаточно сравнить его со сохранённым, чтобы понять,
нужно ли перезаливать раздел через `/api/full-section/<section>`. Хэш не зависит от
`mtime` и переездов сервера — меняется только при реальном изменении вопросов.

Пример:

```bash
curl -s https://interviewasker.usachborodach.ru/api/sections | jq '.sections[] | {name, hash}'

curl -s https://interviewasker.usachborodach.ru/api/full-section/base | jq '.[0]'
# {"question": "Аббревиатура ACID, как расшифровывается?", "answer": "- ...",
#  "id": "acid", "category": "base"}

curl -s https://interviewasker.usachborodach.ru/api/base/random | jq
# {"success": true, "question": "...", "answer": "...", "position": 3}

curl -s https://interviewasker.usachborodach.ru/api/ml/random | jq
# {"success": true, "id": 42, "category": "RAG",
#  "question": "Как работает техника HyDE...", "answer": "1. ..."}
```

Порядок в `/api/full-section` и `/api/full-section/<section>` — по разделам, внутри раздела по имени файла.

## Роутинг: важное

- `/<section>` — единственный динамический шаблон. Он не перекрывает
  `/Drewz1312-ml` и `/api/...` — Werkzeug отдаёт приоритет статическим сегментам.
- Имя раздела валидируется регуляркой `[A-Za-z0-9_-]+`, так что `../etc/passwd`
  и подобное отбивается с `404` ещё до любого обращения к файловой системе.
- Если каталога `<section>/` нет (или в нём нет `.md`-файлов) — `404`.

## Запуск тестов

```bash
pytest -q
```

Тесты используют `tmp_path`; реальная директория и какая-либо БД не нужны.