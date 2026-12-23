# 🌍 Balance - Blockchain-Based Green Credit System

A real-time IoT system that monitors energy consumption and calculates carbon emissions, converting them into green credits for blockchain-based environmental accountability.

## 📋 Features

- **Real-time Monitoring**: ESP32 sensor integration via MQTT
- **Carbon Calculation**: Accurate CO₂ emission calculations based on power consumption
- **Air Quality Adjustment**: Credits adjusted based on ambient air quality (CO₂ ppm / AQI)
- **Wallet System**: Track green credits per device
- **RESTful API**: Easy integration with web/mobile apps

## 🏗️ Architecture

```
ESP32 Sensors → MQTT Broker → MQTT Listener → Flask API → Carbon Calculator
                                                    ↓
                                              Wallet Database
```

## 📁 Project Structure

```
Balance/
├── backend/
│   ├── api/
│   │   └── app.py              # Flask REST API
│   ├── services/
│   │   ├── carbon_calculator.py # Emission calculation logic
│   │   └── mqtt_listener.py     # MQTT subscriber
│   ├── config/                  # Configuration files
│   └── database/                # Database modules
├── data/
│   └── wallet.json              # Wallet storage
└── requirements.txt             # Python dependencies
```

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- ESP32 with sensors

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/balance.git
   cd balance
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the Flask API**
   ```bash
   python backend/api/app.py
   ```

4. **Run the MQTT Listener** (in a separate terminal)
   ```bash
   python backend/services/mqtt_listener.py
   ```

## 📡 API Endpoints

### POST `/api/sensor`
Submit sensor data for emission calculation

**Request Body:**
```json
{
  "device_id": "ESP32_01",
  "voltage": 230.5,
  "current": 2.1,
  "power": 483.0,
  "co2_ppm": 420,
  "duration_hr": 0.00027,
  "gps": {"lat": 28.7041, "lon": 77.1025},
  "timestamp": "2025-11-14T10:30:00"
}
```

**Response:**
```json
{
  "status": "success",
  "wallet_balance": 99.95,
  "calculation_result": {
    "device_id": "ESP32_01",
    "emission_kg": 0.000115,
    "credit_change": -0.000138,
    "message": "Device ESP32_01 emitted 0.000115 kg CO₂e..."
  }
}
```

## 🧪 Testing

With your ESP32 online, verify ingestion using:

```bash
curl http://localhost:5000/api/realtime/full?device_id=esp32_demo_1
```

## 🔧 Configuration

Edit MQTT settings in `backend/services/mqtt_listener.py`:
```python
BROKER = "broker.hivemq.com"
TOPIC = "balance/plantA/line1/esp32_demo_1"
```

## 📊 Emission Factors

- **Electricity**: 0.85 kg CO₂e per kWh (Indian grid average)
- **Air Quality Multiplier**: 0.2x to 1.2x based on CO₂ ppm

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

MIT License - feel free to use this project for your hackathon or commercial purposes.

## 👨‍💻 Authors

- Your Name - Initial work

## 🙏 Acknowledgments

- Mosquitto MQTT
- Flask Framework
- ESP32 Community
