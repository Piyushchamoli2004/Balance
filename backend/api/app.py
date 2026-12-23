# --------------------------------------------------------------
#  Balance: A Blockchain-Based Green Credit System
#  Module: Flask API + Calculation Module Integration
#  (with persistent wallet balance)
# --------------------------------------------------------------

from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from datetime import datetime
import sys
import os
import json

# Global experiment state
EXP_STATE = {
    "mode": False,
    "phase": "IDLE",
    "start_time": None
}

# Add backend directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'services'))

from services.carbon_calculator import calculate_sensor_emission
from database import WalletDatabase

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# ---------- Rate Limiter ----------
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],          # No global limit; applied per-route as needed
    storage_uri="memory://",
)
# ----------------------------------

COMPLIANCE_MONTHLY_LIMIT_KG = 5000.0

# ---------- Initialize Database ----------
db = WalletDatabase("wallet.json")

# Create default device if none exist
if not db.get_all_devices():
    db.create_device("default-device", 100.0)
# -----------------------------------------


# ===== SENSOR INGESTION =====

@app.route("/api/sensor", methods=["POST"])
@limiter.limit("120 per minute")   # Protect against flooding; ESP32 typically sends ~1/sec
def receive_sensor_data():
    """Submit sensor data from MQTT or IoT devices"""
    try:
        data = request.get_json()
        device_id = data.get('device_id', 'default-device')

        if not device_id:
            return jsonify({"error": "device_id required"}), 400

        # Ensure device exists
        if not db.get_device_wallet(device_id):
            db.create_device(device_id, 100.0)

        # Get current device balance
        device_wallet = db.get_device_wallet(device_id)
        current_balance = device_wallet["balance"]

        calibration_meta = db.get_baseline_calibration(device_id)
        calibration_started_at = calibration_meta.get("started_at")

        # Recent history powers baseline and tamper correlation logic
        recent_transactions = db.get_device_transactions(device_id, limit=500)

        # Run calculation using current balance and recent history context
        result = calculate_sensor_emission(
            data,
            current_balance,
            recent_transactions,
            calibration_started_at,
            experiment_mode=EXP_STATE["mode"],
            experiment_phase=EXP_STATE["phase"]
        )

        # Update and persist balance
        new_balance = result.get("wallet_balance", current_balance)
        db.update_device_balance(device_id, new_balance)

        # Merge original sensor data with calculation result for storage
        full_data = {**data, **result}

        # Record transaction with full sensor data
        db.add_transaction(device_id, full_data)

        # Log to experiment.json
        try:
            exp_file = os.path.join(os.path.dirname(__file__), '..', '..', 'experiment.json')
            log_entry = {
                "timestamp": result.get("timestamp"),
                "co2_ppm": result.get("co2_ppm"),
                "power_watts": result.get("power_watts"),
                "baseline_ppm": result.get("baseline_co2_ppm"),
                "delta_ppm": result.get("delta_co2_ppm"),
                "expected_delta_ppm": result.get("expected_delta_ppm"),
                "motion_anomaly": result.get("motion_anomaly"),
                "behavior_mismatch": result.get("behavior_mismatch_flag"),
                "tamper_risk": result.get("tamper_risk"),
                "alerts": result.get("alerts"),
                "phase": EXP_STATE["phase"],
                "experiment_mode": EXP_STATE["mode"],
                "baseline_used": result.get("baseline_co2_ppm")
            }
            logs = []
            if os.path.exists(exp_file):
                with open(exp_file, "r") as f:
                    try:
                        logs = json.load(f)
                    except json.JSONDecodeError:
                        pass
            logs.append(log_entry)
            with open(exp_file, "w") as f:
                json.dump(logs, f, indent=2)
        except Exception as e:
            print(f"Error writing to experiment.json: {e}")

        # Return JSON
        return jsonify({
            "status": "success",
            "device_id": device_id,
            "wallet_balance": new_balance,
            "calculation_result": result,
            "timestamp": result.get("timestamp")
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400


# ===== REAL-TIME DATA =====

@app.route("/api/realtime/emissions", methods=["GET"])
def get_realtime_emissions():
    """Get real-time emission data for dashboard"""
    try:
        device_id = request.args.get('device_id', 'default-device')

        # Get latest transactions
        transactions = db.get_device_transactions(device_id, limit=1)

        if transactions:
            latest = transactions[0]
            monthly_usage_kg = db.get_device_monthly_emissions(device_id)
            compliance_ok = monthly_usage_kg <= COMPLIANCE_MONTHLY_LIMIT_KG
            return jsonify({
                "status": "success",
                "emission_rate": latest.get("emission_kg", 0),
                "power_watts": latest.get("power_watts", 0),
                "co2_ppm": latest.get("co2_ppm", 0),
                "timestamp": latest.get("timestamp"),
                "device_id": device_id
            }), 200
        else:
            return jsonify({
                "status": "success",
                "emission_rate": 0,
                "power_watts": 0,
                "co2_ppm": 0,
                "timestamp": datetime.now().isoformat(),
                "device_id": device_id
            }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/realtime/full", methods=["GET"])
def get_realtime_full():
    """Get full real-time sensor data for dashboard"""
    try:
        device_id = request.args.get('device_id', 'default-device')

        # Get latest transaction with all sensor data
        transactions = db.get_device_transactions(device_id, limit=1)

        if transactions:
            latest = transactions[0]
            monthly_usage_kg = db.get_device_monthly_emissions(device_id)
            compliance_ok = monthly_usage_kg <= COMPLIANCE_MONTHLY_LIMIT_KG

            # Calculate data age for live indicator
            try:
                tx_time = datetime.fromisoformat(latest.get("timestamp", ""))
                data_age = (datetime.utcnow() - tx_time).total_seconds()
                is_live = data_age < 10  # Data is "live" if less than 10 seconds old
            except:
                data_age = None
                is_live = False

            return jsonify({
                "status": "success",
                "device_id": device_id,
                "timestamp": latest.get("timestamp"),
                "is_live": is_live,
                "data_age_seconds": data_age,
                "experiment_mode": EXP_STATE["mode"],
                "experiment_phase": EXP_STATE["phase"],
                # Power/Energy data
                "voltage": latest.get("voltage", 0),
                "current": latest.get("current", 0),
                "power_watts": latest.get("power_watts", 0),
                "energy_kwh": latest.get("energy_kwh", 0),
                # CO2 & Emissions
                "co2_ppm": latest.get("co2_ppm", 0),
                "emission_kg": latest.get("emission_kg", 0),
                "aq_factor": latest.get("aq_factor", 1.0),
                # Scope 1 - Direct CO2 (Delta)
                "scope1_kg": latest.get("scope1_kg", 0),
                "delta_co2_ppm": latest.get("delta_co2_ppm", 0),
                "baseline_co2_ppm": latest.get("baseline_co2_ppm", 420),
                "co2_severity": latest.get("co2_severity", "NO_DATA"),
                "penalty_factor": latest.get("penalty_factor", 1.0),
                "nonfunctional_baseline_ppm": latest.get("nonfunctional_baseline_ppm", 420),
                "functional_avg_ppm": latest.get("functional_avg_ppm", 0),
                "emission_signature_ppm": latest.get("emission_signature_ppm", 0),
                "ucl_co2_ppm": latest.get("ucl_co2_ppm", 540),
                "baseline_status": latest.get("baseline_status", "NORMAL"),
                "calibration_day_count": latest.get("calibration_day_count", 0),
                "calibration_target_days": latest.get("calibration_target_days", 7),
                "calibration_progress_pct": latest.get("calibration_progress_pct", 0),
                "calibration_state": latest.get("calibration_state", "PENDING"),
                "auditor_approved": latest.get("auditor_approved", False),
                "auditor_status": latest.get("auditor_status", "PENDING"),
                "calibration_started_at": latest.get("calibration_started_at"),
                # Scope 2 - Electricity
                "scope2_kg": latest.get("scope2_kg", 0),
                # Environmental
                "temperature": latest.get("temperature", 0),
                "humidity": latest.get("humidity", 0),
                # Motion/Tamper (MPU6050)
                "mpu": latest.get("mpu", {}),
                # GPS Location
                "gps": latest.get("gps", {}),
                # Wallet
                "wallet_balance": latest.get("wallet_balance", 0),
                "credit_change": latest.get("credit_change", 0),
                # Compliance indicator
                "monthly_limit_kg": COMPLIANCE_MONTHLY_LIMIT_KG,
                "monthly_usage_kg": monthly_usage_kg,
                "compliance_status": "COMPLIANT" if compliance_ok else "NON_COMPLIANT",
                "compliance_ok": compliance_ok,
                # Alerts and tamper flags
                "motion_flag": latest.get("motion_flag", False),
                "location_flag": latest.get("location_flag", False),
                "ambient_drop_flag": latest.get("ambient_drop_flag", False),
                "disconnect_flag": latest.get("disconnect_flag", False),
                "gps_distance_m": latest.get("gps_distance_m", 0),
                "tamper_alerts": latest.get("tamper_alerts", []),
                "alerts": latest.get("alerts", []),
                "ax_offset": latest.get("ax_offset", 0),
                "ay_offset": latest.get("ay_offset", 0),
                "az_offset": latest.get("az_offset", 0),
                "motion_raw_g": latest.get("motion_raw_g", 0),
                "motion_filtered_g": latest.get("motion_filtered_g", 0),
                "motion_mean_g": latest.get("motion_mean_g", 0),
                "motion_std_g": latest.get("motion_std_g", 0),
                "motion_threshold_g": latest.get("motion_threshold_g", 0.08),
                "sustained_motion_seconds": latest.get("sustained_motion_seconds", 0),
                "sustained_motion_flag": latest.get("sustained_motion_flag", False),
                "baseline_tilt_deg": latest.get("baseline_tilt_deg", 0),
                "tilt_deg": latest.get("tilt_deg", 0),
                "tilt_change_deg": latest.get("tilt_change_deg", 0),
                "tilt_change_flag": latest.get("tilt_change_flag", False),
                "motion_anomaly": latest.get("motion_anomaly", False),
                "emission_drop_flag": latest.get("emission_drop_flag", False),
                "behavior_mismatch_flag": latest.get("behavior_mismatch_flag", False),
                "tamper_risk": latest.get("tamper_risk", False),
                "expected_delta_ppm": latest.get("expected_delta_ppm", 0),
                "current_delta_ppm": latest.get("current_delta_ppm", 0)
            }), 200
        else:
            return jsonify({
                "status": "no_data",
                "message": "No sensor data available yet",
                "device_id": device_id,
                "timestamp": datetime.now().isoformat(),
                "monthly_limit_kg": COMPLIANCE_MONTHLY_LIMIT_KG,
                "monthly_usage_kg": 0,
                "compliance_status": "COMPLIANT",
                "compliance_ok": True
            }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ===== BASELINE CALIBRATION =====

@app.route("/api/baseline/start", methods=["POST"])
def start_baseline_calibration():
    """Start or restart 7-day baseline calibration window for a device."""
    try:
        data = request.get_json(silent=True) or {}
        device_id = data.get("device_id") or request.args.get("device_id") or "default-device"

        if not db.get_device_wallet(device_id):
            db.create_device(device_id, 100.0)

        result = db.start_baseline_calibration(device_id)
        if "error" in result:
            return jsonify({"status": "error", "message": result["error"]}), 400

        return jsonify({"status": "success", **result}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/baseline/status", methods=["GET"])
def baseline_calibration_status():
    """Get baseline calibration metadata for a device."""
    try:
        device_id = request.args.get("device_id", "default-device")
        calibration = db.get_baseline_calibration(device_id)
        return jsonify({
            "status": "success",
            "device_id": device_id,
            "calibration": calibration
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ===== WALLET =====

@app.route("/api/wallet", methods=["GET", "POST"])
def wallet_endpoint():
    """GET: Fetch wallet balance | POST with {'reset': true}: Reset wallet"""
    try:
        if request.method == "GET":
            device_id = request.args.get('device_id', 'default-device')
            wallet = db.get_device_wallet(device_id)

            if not wallet:
                return jsonify({"status": "error", "message": f"Device {device_id} not found"}), 404

            return jsonify({
                "status": "success",
                "device_id": device_id,
                "wallet": wallet
            }), 200

        # POST: Reset wallet
        data = request.get_json(silent=True) or {}
        device_id = data.get('device_id', 'default-device')

        if data.get("reset"):
            db.reset_device_balance(device_id, 100.0)
            wallet = db.get_device_wallet(device_id)
            return jsonify({
                "status": "success",
                "message": f"Wallet for {device_id} reset to 100.0",
                "wallet": wallet
            }), 200

        return jsonify({"status": "error", "message": "Invalid action"}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ===== TRANSACTIONS =====

@app.route("/api/transactions", methods=["GET"])
def get_transactions():
    """Get transaction history for a device"""
    try:
        device_id = request.args.get('device_id', 'default-device')
        limit = request.args.get('limit', 100, type=int)

        transactions = db.get_device_transactions(device_id, limit)

        return jsonify({
            "status": "success",
            "device_id": device_id,
            "transactions": transactions,
            "count": len(transactions)
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ===== DEVICE MANAGEMENT =====

@app.route("/api/devices", methods=["GET"])
def list_devices():
    """Get all registered devices"""
    try:
        all_devices = db.get_all_devices()
        return jsonify({
            "status": "success",
            "devices": all_devices,
            "count": len(all_devices)
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/devices", methods=["POST"])
def create_device():
    """Register a new device"""
    try:
        data = request.get_json()
        device_id = data.get('device_id')
        initial_balance = data.get('initial_balance', 100.0)

        if not device_id:
            return jsonify({"status": "error", "message": "device_id is required"}), 400

        # Check if device already exists
        if db.get_device_wallet(device_id):
            return jsonify({"status": "error", "message": f"Device {device_id} already exists"}), 400

        result = db.create_device(device_id, initial_balance)

        if "error" in result:
            return jsonify({"status": "error", "message": result["error"]}), 400

        return jsonify(result), 201
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/devices/<device_id>/wallet", methods=["GET"])
def get_device_wallet(device_id):
    """Get wallet for a specific device"""
    try:
        wallet = db.get_device_wallet(device_id)

        if wallet is None:
            return jsonify({"status": "error", "message": f"Device {device_id} not found"}), 404

        return jsonify({
            "status": "success",
            "device_id": device_id,
            "wallet": wallet
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/devices/<device_id>/transactions", methods=["GET"])
def get_device_transactions(device_id):
    """Get transaction history for a specific device"""
    try:
        limit = request.args.get('limit', 100, type=int)
        transactions = db.get_device_transactions(device_id, limit)

        return jsonify({
            "status": "success",
            "device_id": device_id,
            "transactions": transactions,
            "count": len(transactions)
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ===== STATS =====

@app.route("/api/stats", methods=["GET"])
def get_stats():
    """Get overall system statistics"""
    try:
        stats = db.get_stats()
        return jsonify({
            "status": "success",
            "stats": stats
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ===== COMPLIANCE =====

@app.route("/api/compliance", methods=["GET"])
def get_compliance():
    """Get compliance status using real monthly emission data"""
    try:
        device_id = request.args.get('device_id', 'default-device')
        monthly_limit = COMPLIANCE_MONTHLY_LIMIT_KG

        # Pull real monthly usage from the database
        current_usage = db.get_device_monthly_emissions(device_id)

        status = "compliant" if current_usage <= monthly_limit else "deficit"

        return jsonify({
            "status": status,
            "device_id": device_id,
            "current_usage": current_usage,
            "monthly_limit": monthly_limit,
            "remaining": round(monthly_limit - current_usage, 3),
            "percentage_used": round((current_usage / monthly_limit) * 100, 2)
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ========== EXPERIMENT MODE ENDPOINTS ==========

@app.route("/api/experiment/start", methods=["POST"])
def experiment_start():
    EXP_STATE["mode"] = True
    EXP_STATE["phase"] = "BASELINE"
    EXP_STATE["start_time"] = datetime.utcnow().isoformat()
    return jsonify({"status": "success", "experiment_state": EXP_STATE})

@app.route("/api/experiment/phase", methods=["POST"])
def experiment_phase():
    data = request.get_json() or {}
    phase = data.get("phase", "IDLE")
    if phase in ["BASELINE", "FUNCTIONAL", "ATTACK"]:
        EXP_STATE["phase"] = phase
        return jsonify({"status": "success", "experiment_state": EXP_STATE})
    return jsonify({"status": "error", "message": "Invalid phase"}), 400

@app.route("/api/experiment/stop", methods=["POST"])
def experiment_stop():
    EXP_STATE["mode"] = False
    EXP_STATE["phase"] = "IDLE"
    return jsonify({"status": "success", "experiment_state": EXP_STATE})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)