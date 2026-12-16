#!/usr/bin/env python3
"""GPS-симулятор смартфона мешканця (Варіант 1, МК2)."""
import json
import os
import signal
import threading
import time
import paho.mqtt.client as mqtt

HOST = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "8883"))
CA = os.getenv("MQTT_CA", "certs/ca.crt")
USER = os.getenv("MQTT_GPS_USER", "phone_tracker")
PASS = os.getenv("MQTT_PASS_PHONE_TRACKER", "")
BASE_TOPIC = "flat/mobile/phone"

# Маршрут: квартира (50.4501, 30.5234) -> вихід із геозони (>300 м) -> повернення додому
WAYPOINTS = [
    (50.4501, 30.5234, 0.0),   # Вдома (0 м)
    (50.4512, 30.5245, 4.5),   # Виходить із двору (~145 м)
    (50.4525, 30.5260, 5.2),   # Перетин межі 300 м (~325 м) -> спрацює «Економ»
    (50.4550, 30.5285, 25.0),  # Поїздка у справах (~650 м)
    (50.4580, 30.5310, 35.0),  # Віддалена точка (~1030 м)
    (50.4545, 30.5278, 28.0),  # Повернення додому (~580 м)
    (50.4520, 30.5252, 12.0),  # Наближення (~245 м, вхід у зону) -> уставка 21 °C
    (50.4503, 30.5236, 3.0),   # Біля під'їзду (~26 м)
]


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sim-phone-tracker")
    client.username_pw_set(USER, PASS)
    client.tls_set(ca_certs=CA)
    # Last Will: при аварійному обриві брокер опублікує offline
    client.will_set(f"{BASE_TOPIC}/status", "offline", qos=1, retain=True)

    connected = threading.Event()

    def on_connect(c, userdata, flags, rc, props=None):
        if not rc.is_failure:
            print(f"[{USER}] підключено до {HOST}:{PORT}", flush=True)
            c.publish(f"{BASE_TOPIC}/status", "online", qos=1, retain=True)
            connected.set()

    client.on_connect = on_connect
    client.connect(HOST, PORT, keepalive=10)
    client.loop_start()
    connected.wait(10)

    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())

    battery = 92
    idx = 0
    while not stop.is_set():
        lat, lon, speed = WAYPOINTS[idx]
        payload = {
            "lat": lat,
            "lon": lon,
            "location": f"{lat},{lon}",
            "speed": speed,
            "battery": battery,
            "ts": int(time.time()),
        }
        client.publish(f"{BASE_TOPIC}/telemetry", json.dumps(payload), qos=0)
        print(f"[GPS] ({lat}, {lon}) | speed={speed} km/h | bat={battery}%", flush=True)
        battery = max(15, battery - 1)
        idx = (idx + 1) % len(WAYPOINTS)
        stop.wait(4.0)

    client.publish(f"{BASE_TOPIC}/status", "offline", qos=1, retain=True).wait_for_publish(2)
    client.disconnect()
    client.loop_stop()


if __name__ == "__main__":
    main()