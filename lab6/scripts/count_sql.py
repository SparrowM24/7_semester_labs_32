"""Подсчёт SQL-запросов для запроса А (таблица 6).
Запуск: python scripts/count_sql.py <файл-журнала-приложения>"""
import sys, time, httpx

LOG = sys.argv[1]
QUERY_A = """query A($status: OrderStatus) { orders(status: $status) {
  id status total customerName restaurant { name }
  items { quantity price dish { name } } } }"""

def count_selects(text):
    return sum(1 for line in text.splitlines()
               if "sqlalchemy.engine.Engine" in line
               and line.split("Engine", 1)[1].strip().startswith(("SELECT", "INSERT", "UPDATE", "DELETE")))

for status in ["CANCELLED", "READY", None]:
    start = len(open(LOG, encoding="utf-8").read())
    r = httpx.post("http://localhost:8000/graphql",
                   json={"query": QUERY_A, "variables": {"status": status}}).json()
    time.sleep(0.5)
    tail = open(LOG, encoding="utf-8").read()[start:]
    print(f"{status or 'не указано':<12} заказов: {len(r['data']['orders']):>3}  SQL-запросов: {count_selects(tail)}")
