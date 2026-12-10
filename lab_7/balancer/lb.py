"""Балансировщик нагрузки на Flask: Round Robin и фоновая проверка /health."""
import os
import threading
import time

import requests
from flask import Flask, Response, jsonify, request

app = Flask(__name__)
lock = threading.Lock()
pool = []      # [{"host": ..., "port": ..., "alive": bool}]
counter = 0    # номер очередного запроса n

for addr in os.getenv("INSTANCES", "localhost:5001,localhost:5002,localhost:5003").split(","):
    host, port = addr.split(":")
    pool.append({"host": host, "port": int(port), "alive": False})


def check(inst):
    try:
        r = requests.get(f"http://{inst['host']}:{inst['port']}/health", timeout=1)
        return r.status_code == 200
    except requests.RequestException:
        return False


def health_loop():
    while True:
        for inst in list(pool):
            alive = check(inst)
            if alive != inst["alive"]:
                print(f"{inst['host']}:{inst['port']} -> {'доступен' if alive else 'недоступен'}",
                      flush=True)
            inst["alive"] = alive
        time.sleep(5)


@app.get("/instances")
def list_instances():
    return jsonify([{"address": f"{i['host']}:{i['port']}",
                     "state": "доступен" if i["alive"] else "недоступен"} for i in pool])


@app.post("/instances")
def add_instance():
    data = request.get_json()
    inst = {"host": data["host"], "port": int(data["port"]), "alive": False}
    inst["alive"] = check(inst)
    with lock:
        pool.append(inst)
    return jsonify(added=f"{inst['host']}:{inst['port']}"), 201


@app.delete("/instances/<host>:<int:port>")
def delete_instance(host, port):
    with lock:
        for inst in pool:
            if inst["host"] == host and inst["port"] == port:
                pool.remove(inst)
                return jsonify(deleted=f"{host}:{port}")
    return jsonify(error="экземпляр не найден"), 404


@app.route("/", defaults={"path": ""}, methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
@app.route("/<path:path>", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
def proxy(path):
    global counter
    with lock:
        active = [i for i in pool if i["alive"]]
        if not active:
            return jsonify(error="нет доступных экземпляров"), 503
        inst = active[counter % len(active)]   # i = n mod k
        counter += 1
    url = f"http://{inst['host']}:{inst['port']}/{path}"
    try:
        r = requests.request(request.method, url, params=request.args,
                             data=request.get_data(),
                             headers={"Content-Type": request.content_type or ""},
                             timeout=5)
    except requests.RequestException:
        return jsonify(error=f"экземпляр {inst['host']}:{inst['port']} не ответил"), 502
    return Response(r.content, r.status_code, content_type=r.headers.get("Content-Type"))


if __name__ == "__main__":
    threading.Thread(target=health_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=8000, debug=False)
