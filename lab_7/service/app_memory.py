"""Первый вариант сервиса (раздел II): счётчик в памяти процесса."""
import os

from flask import Flask, jsonify

INSTANCE_ID = os.getenv("INSTANCE_ID", "1")
PORT = int(os.getenv("PORT", "5001"))
app = Flask(__name__)
visits = 0  # состояние экземпляра


@app.get("/health")
def health():
    return jsonify(status="ok", instance=INSTANCE_ID)


@app.get("/process")
def process():
    return jsonify(instance=INSTANCE_ID)


@app.post("/visits")
def add_visit():
    global visits
    visits += 1
    return jsonify(visits=visits, instance=INSTANCE_ID)


@app.get("/visits")
def get_visits():
    return jsonify(visits=visits, instance=INSTANCE_ID)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=False)
