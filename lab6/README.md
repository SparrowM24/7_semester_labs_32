# Лабораторная работа №6. GraphQL-интерфейс сервиса доставки еды

```bash
docker compose up --build                     # запуск
docker compose run --rm api python -m app.seed  # заполнение базы
```

GraphiQL: http://localhost:8000/graphql

Модули: `app/db.py` – таблицы и чтение, `app/services.py` – бизнес-операции,
`app/events.py` – события, `app/schema.py` – схема GraphQL, `app/seed.py` – заполнение базы.

Подсчёт SQL-запросов для таблицы 6 (приложение запущено локально, журнал в файле):
`python scripts/count_sql.py app.log`
