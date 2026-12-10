"""Проверочные запросы к балансировщику.
python client.py process   - 9 запросов GET /process
python client.py visits    - 30 запросов POST /visits и 3 запроса GET /visits
"""
import sys
import requests

LB = "http://localhost:8000"

if sys.argv[1] == "process":
    for n in range(9):
        print(n, requests.get(f"{LB}/process").json())
elif sys.argv[1] == "visits":
    for _ in range(30):
        requests.post(f"{LB}/visits")
    for _ in range(3):
        print(requests.get(f"{LB}/visits").json())
