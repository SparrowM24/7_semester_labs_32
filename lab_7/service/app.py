"""Экземпляр сервиса: счётчик посещений в PostgreSQL и периодическая задача."""
import logging
import os
import threading
import time

import psycopg
from flask import Flask, jsonify

INSTANCE_ID = os.getenv("INSTANCE_ID", "1")
PORT = int(os.getenv("PORT", "5001"))
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/lab7")
JOB_KEY = 7001  # ключ блокировки, одинаковый для всех экземпляров

logging.basicConfig(level=logging.INFO,
                    format=f"%(asctime)s [instance {INSTANCE_ID}] %(message)s")
log = logging.getLogger("service")
app = Flask(__name__)


def connect(autocommit=True):
    return psycopg.connect(DATABASE_URL, autocommit=autocommit)


@app.get("/health")
def health():
    return jsonify(status="ok", instance=INSTANCE_ID)


@app.get("/process")
def process():
    return jsonify(instance=INSTANCE_ID)


@app.post("/visits")
def add_visit():
    with connect() as conn:
        value = conn.execute(
            "UPDATE counters SET value = value + 1 WHERE name = 'visits' RETURNING value"
        ).fetchone()[0]
    return jsonify(visits=value, instance=INSTANCE_ID)


@app.get("/visits")
def get_visits():
    with connect() as conn:
        value = conn.execute("SELECT value FROM counters WHERE name = 'visits'").fetchone()[0]
    return jsonify(visits=value, instance=INSTANCE_ID)


def run_job():
    slot = int(time.time()) // 10 * 10          # начало 10-секундного интервала
    with connect(autocommit=False) as conn:     # одна транзакция, COMMIT при выходе
        locked = conn.execute("SELECT pg_try_advisory_xact_lock(%s)", (JOB_KEY,)).fetchone()[0]
        if not locked:
            log.info("слот %s: блокировка занята, запуск пропущен", slot)
            return
        done = conn.execute("SELECT 1 FROM job_runs WHERE slot = %s", (slot,)).fetchone()
        if done:
            log.info("слот %s: задача уже выполнена, запуск пропущен", slot)
            return
        log.info("слот %s: задача выполняется этим экземпляром", slot)
        conn.execute("INSERT INTO job_runs (slot, instance_id) VALUES (%s, %s)",
                     (slot, INSTANCE_ID))


def job_loop():
    while True:
        time.sleep(10)
        try:
            run_job()
        except Exception as e:
            log.error("ошибка фоновой задачи: %s", e)


if __name__ == "__main__":
    threading.Thread(target=job_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT, debug=False)
