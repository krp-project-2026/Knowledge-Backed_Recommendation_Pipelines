import json
import os
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone

import pika
from flask import Flask, jsonify, render_template

RABBIT_HOST = os.getenv("RABBIT_HOST", "rabbitmq")
RABBIT_PORT = int(os.getenv("RABBIT_PORT", "5672"))
RABBIT_USERNAME = os.getenv("RABBIT_USERNAME", "krp_user")
RABBIT_PASSWORD = os.getenv("RABBIT_PASSWORD", "krp_password")
RABBIT_VHOST = os.getenv("RABBIT_VHOST", "/")
RABBIT_READ_QUEUE = os.getenv("RABBIT_READ_QUEUE",
                                "pt.telemetry.transformed")
MAX_POINTS = int(os.getenv("MAX_POINTS", "1000"))  # ring buffer length
PREFETCH = int(os.getenv("PREFETCH", "50"))

# Signals expected in telemetry messages
SIGNALS = ["temperature", "sg", "ph", "o2", "conductivity", "pressure", "batch_id"]

buffer_lock = threading.Lock()
buffer = deque(maxlen=MAX_POINTS)

app = Flask(__name__)

def to_float(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        v = v.strip()
        if v == "":
            return None
        try:
            return float(v)
        except ValueError:
            return None
    return None

def parse_timestamp(ts: str) -> str:
    if not ts:
        return datetime.now(timezone.utc).isoformat()
    ts = ts.strip()
    ts = re.sub(r"T(\d):", lambda m: f"T0{m.group(1)}:", ts)

    # Convert 'Z' to '+00:00' for fromisoformat
    ts_norm = ts.replace("Z", "+00:00")

    try:
        datetime.fromisoformat(ts_norm)
        return ts if ts.endswith("Z") else ts_norm
    except Exception:
        return datetime.now(timezone.utc).isoformat()

def add_point(point: dict) -> None:
    normalized = {"timestamp": parse_timestamp(point.get("timestamp"))}
    for k in SIGNALS:
        if k != "batch_id":
            normalized[k] = to_float(point.get(k))

    with buffer_lock:
        buffer.append(normalized)

def rabbit_consumer_loop():
    credentials = pika.PlainCredentials(RABBIT_USERNAME, RABBIT_PASSWORD)
    params = pika.ConnectionParameters(
        host=RABBIT_HOST,
        port=RABBIT_PORT,
        virtual_host=RABBIT_VHOST,
        credentials=credentials,
        heartbeat=30,
        blocked_connection_timeout=30,
        connection_attempts=3,
        retry_delay=2,
    )

    while True:
        try:
            print(
                f"[consumer] Connecting to {RABBIT_HOST}:{RABBIT_PORT} vhost={RABBIT_VHOST} user={RABBIT_USERNAME} queue={RABBIT_READ_QUEUE}")
            def on_message(ch, method, properties, body):
                try :
                    raw = body.decode("utf-8", errors="replace").strip()
                    msg = json.loads(raw)
                    if isinstance(msg, str):
                        msg = json.loads(msg)

                    if isinstance(msg, list):
                        for item in msg:
                            if isinstance(item, dict):
                                add_point(item)
                    elif isinstance(msg, dict):
                        add_point(msg)
                    else:
                        print(f"[consumer] Unsupported message type: {type(msg)} raw={raw[:200]}")
                except Exception as e:
                    print(f"[consumer] Parse error: {repr(e)} raw={body[:300]!r}")
                finally:
                    ch.basic_ack(delivery_tag=method.delivery_tag)

            connection = pika.BlockingConnection(params)
            channel = connection.channel()
            channel.queue_declare(queue=RABBIT_READ_QUEUE, durable=True)
            channel.basic_consume(queue=RABBIT_READ_QUEUE,
                                  on_message_callback=on_message)
            channel.start_consuming()

            print("[consumer] Connected and consuming.")

        except Exception as e:
            print(f"[consumer] ERROR: {repr(e)}")
            time.sleep(5)

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/api/latest")
def api_latest():
    with buffer_lock:
        points = list(buffer)

    # Convert to columnar form for the JS chart
    timestamps = [p.get("timestamp") for p in points]
    series = {k: [p.get(k) for p in points] for k in SIGNALS}

    # Also return last point (for live readouts)
    last = points[-1] if points else {}

    return jsonify({
            "count": len(points),
            "timestamps": timestamps,
            "series": series,
            "last": last,
        }
    )

if __name__ == "__main__":
    # Start RabbitMQ consumer thread
    consumer_thread = threading.Thread(target=rabbit_consumer_loop, daemon=True)
    consumer_thread.start()

    # Flask on 0.0.0.0:8080 for Docker
    app.run(host="0.0.0.0", port=8080, debug=False)

