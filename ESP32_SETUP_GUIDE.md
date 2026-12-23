# ESP32 Real Sensor Data - Setup Guide

## ✅ What Was Changed

Your backend now connects to **HiveMQ Cloud MQTT Broker** (same as your ESP32):
- `mqtt_listener.py` - Updated to connect to `broker.hivemq.com`
- `db.py` - Now stores ALL sensor data (temperature, humidity, MPU, GPS)
- `app.py` - Added `/api/realtime/full` endpoint for dashboard
- `dashboard.html` - Already configured (no auth required)

---

## 🚀 How to Run

### 1️⃣ Flash ESP32 (Already Done)
Your ESP32 code publishes to:
```
Broker: broker.hivemq.com:1883
Topic: balance/plantA/line1/esp32_demo_1
Device ID: esp32_demo_1
Interval: Every 2 seconds
```

### 2️⃣ Start Flask Backend
```powershell
cd a:\Balance\backend\api
python app.py
```
Should see:
```
* Running on http://0.0.0.0:5000
```

### 3️⃣ Start MQTT Listener (NEW TERMINAL)
```powershell
cd a:\Balance\backend\services
python mqtt_listener.py
```
Should see:
```
Received from MQTT: {"device_id": "esp32_demo_1", "voltage": 230.5, ...}
```

### 4️⃣ Open Dashboard
```
Open: a:\Balance\frontend\dashboard.html
OR
Right-click → Open with Live Server (VS Code extension)
```

---

## 📊 Data Flow

```
ESP32 (Real Sensors)
  ↓ WiFi
broker.hivemq.com (Cloud MQTT)
  ↓ Subscribe
mqtt_listener.py (Python)
  ↓ HTTP POST
Flask API (app.py)
  ↓ Store
wallet.json (Database)
  ↓ GET /api/realtime/full
Dashboard (HTML/JS)
```

---

## 🔍 Verify It's Working

### Check MQTT Messages
```powershell
# Terminal 1 - Run MQTT listener
python backend\services\mqtt_listener.py

# Should print every 2 seconds:
# ✅ Received from MQTT: {"device_id": "esp32_demo_1", "voltage": 231.2, "current": 2.3, ...}
```

### Check Dashboard Console (F12)
```javascript
// Should see in browser console:
✅ Updating dashboard with live data: {co2: 850, temp: 23.5, voltage: 230, ...}
```

### Check if Data is Live
- **Green LED on ESP32** - Should blink every 3 seconds (heartbeat)
- **CO2 value on dashboard** - Should update every 2 seconds
- **GPS map** - Should show your ESP32's location
- **Temperature/Humidity** - Should display DHT11 readings

---

## ⚠️ Troubleshooting

### Dashboard shows "No data available"
**Problem:** MQTT listener not running or not receiving data  
**Fix:**
```powershell
# 1. Check if ESP32 is connected (Serial Monitor should show "✅ Published")
# 2. Check if MQTT listener is running
python backend\services\mqtt_listener.py

# 3. Check Flask backend is running
python backend\api\app.py
```

### Sensors show "OFFLINE"
**Problem:** No data received in last 10 seconds  
**Fix:**
- Check ESP32 Serial Monitor for errors
- Verify WiFi connection on ESP32
- Restart ESP32 (press reset button)

### GPS shows "No Signal"
**Problem:** GPS hasn't locked satellites yet  
**Fix:**
- Move ESP32 near window (GPS needs sky view)
- Wait 2-5 minutes for GPS lock
- Check Serial Monitor: `gpsValid` should be `true`

### MQTT Listener can't connect
**Problem:** Network firewall blocking port 1883  
**Fix:**
```powershell
# Test connection
telnet broker.hivemq.com 1883
# OR
Test-NetConnection broker.hivemq.com -Port 1883
```

---

## 📡 Sensor Data Format (ESP32 → Backend)

Your ESP32 sends this JSON every 2 seconds:
```json
{
  "device_id": "esp32_demo_1",
  "voltage": 230.5,
  "current": 2.3,
  "power": 530.15,
  "co2_ppm": 850,
  "temperature": 23.5,
  "humidity": 55.2,
  "mpu": {
    "ax": -200,
    "ay": 150,
    "az": 16384,
    "gx": 10,
    "gy": -5,
    "gz": 2
  },
  "gps": {
    "lat": 28.6139,
    "lon": 77.2090,
    "satellites": 8,
    "valid": true
  }
}
```

---

## 🎯 Next Steps (Optional)

### Switch to Local MQTT Broker
If you want to use local Mosquitto instead of HiveMQ:

1. Install Mosquitto on Windows
2. Update `mqtt_listener.py`:
   ```python
   BROKER = "localhost"
   ```
3. Update ESP32 code:
   ```cpp
   const char* MQTT_BROKER = "192.168.1.100";  // Your PC's IP
   ```

### Add More Devices
Just flash another ESP32 with a different Device ID:
```cpp
const char* DEVICE_ID = "esp32_demo_2";  // Change this
```

---

## ✅ Testing Checklist

- [ ] ESP32 connected to WiFi
- [ ] ESP32 Serial Monitor shows "✅ Published"
- [ ] MQTT listener running and printing messages
- [ ] Flask backend running (port 5000)
- [ ] Dashboard opens without errors
- [ ] CO2 value updates every 2 seconds
- [ ] Temperature shows DHT11 reading
- [ ] GPS map displays location
- [ ] LED indicators work (Green/Yellow/Red)

---

**🎉 You're all set! Your dashboard now shows REAL sensor data from ESP32!**
