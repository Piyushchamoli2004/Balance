import json
import math
from datetime import datetime
import paho.mqtt.client as mqtt
import requests

# UPDATED: Connect to HiveMQ cloud broker (same as ESP32)
BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
TOPIC = "balance/plantA/line1/#"
FLASK_API_URL = "http://127.0.0.1:5000/api/sensor"


def _device_id_from_topic(topic):
    """Extract device_id from topic like balance/plantA/line1/<device>/..."""
    parts = topic.split("/")
    if len(parts) >= 4:
        return parts[3]
    return "esp32_demo_1"


def _safe_number(value, default=0.0):
    """Convert numbers safely and guard against NaN/Infinity."""
    try:
        number = float(value)
        if math.isnan(number) or math.isinf(number):
            return default
        return number
    except (TypeError, ValueError):
        return default


def normalize_payload(payload, topic):
    """Normalize incoming ESP32 payload into backend-friendly shape."""
    if not isinstance(payload, dict):
        return None

    normalized = dict(payload)
    normalized["device_id"] = payload.get("device_id") or _device_id_from_topic(topic)
    normalized["timestamp"] = payload.get("timestamp") or datetime.utcnow().isoformat()

    normalized["voltage"] = _safe_number(payload.get("voltage", 0.0))
    normalized["current"] = _safe_number(payload.get("current", 0.0))
    normalized["power"] = _safe_number(payload.get("power", payload.get("power_watts", 0.0)))
    normalized["co2_ppm"] = int(_safe_number(payload.get("co2_ppm", 0), 0))
    normalized["temperature"] = _safe_number(payload.get("temperature", 0.0))
    normalized["humidity"] = _safe_number(payload.get("humidity", 0.0))

    normalized["mpu"] = payload.get("mpu") if isinstance(payload.get("mpu"), dict) else {}
    normalized["gps"] = payload.get("gps") if isinstance(payload.get("gps"), dict) else {
        "lat": 0.0,
        "lon": 0.0,
        "satellites": 0,
        "valid": False,
    }

    return normalized


def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"[MQTT] Connected to {BROKER}:{MQTT_PORT}")
        client.subscribe(TOPIC)
        print(f"[MQTT] Subscribed to: {TOPIC}")
    else:
        print(f"[MQTT] Connection failed with code: {rc}")


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        normalized = normalize_payload(payload, msg.topic)

        if not normalized:
            print(f"[MQTT] Ignored non-JSON payload on topic: {msg.topic}")
            return

        print(f"[MQTT] Topic: {msg.topic} | Data: {normalized}")
        
        # Send normalized payload to Flask API
        resp = requests.post(FLASK_API_URL, json=normalized, timeout=5)
        print(f"[API] Response: {resp.status_code} - {resp.text[:200]}")

    except Exception as e:
        print("Error processing message:", e)

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
client.connect(BROKER, MQTT_PORT)
client.loop_forever()
