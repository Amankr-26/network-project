# app.py
import threading
import time
import json
import asyncio
from flask import Flask, jsonify, render_template
from scanner import Scanner, load_hosts

app = Flask(__name__, static_folder="static", template_folder="templates")

# load hosts once
HOSTS = load_hosts("hosts.json")
scanner = Scanner(HOSTS)

SCAN_INTERVAL = 8  # seconds

# background loop running scanner periodically
def background_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    while True:
        try:
            loop.run_until_complete(scanner.run_once())
        except Exception as e:
            print("Scan error:", e)
        time.sleep(SCAN_INTERVAL)

t = threading.Thread(target=background_loop, daemon=True)
t.start()

@app.route("/api/status")
def api_status():
    return jsonify(scanner.get_results())

@app.route("/")
def index():
    return render_template("dashboard.html")

if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)


