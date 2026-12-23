"""
Database module for managing device wallets and transactions
Handles persistent storage in JSON format
"""

import json
import os
from datetime import datetime
from pathlib import Path

class WalletDatabase:
    def __init__(self, db_file="wallet.json"):
        self.db_file = db_file
        self.db_dir = os.path.dirname(db_file) or "."
        # Create db directory if it doesn't exist
        if self.db_dir and not os.path.exists(self.db_dir):
            os.makedirs(self.db_dir, exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        """Initialize database if it doesn't exist"""
        if not os.path.exists(self.db_file):
            self._save({
                "devices": {},
                "transactions": [],
                "baseline_calibration": {}
            })
    
    def _load(self):
        """Load database from file"""
        try:
            with open(self.db_file, "r") as f:
                data = json.load(f)
                # Migrate old format if needed
                if "devices" not in data:
                    # Old format: {"balance": 100.0} -> new format with devices
                    old_balance = data.get("balance", 100.0)
                    data = {
                        "devices": {
                            "default-device": {
                                "balance": old_balance,
                                "created": datetime.utcnow().isoformat(),
                                "active": True
                            }
                        },
                        "transactions": [],
                        "baseline_calibration": {}
                    }
                if "baseline_calibration" not in data:
                    data["baseline_calibration"] = {}
                return data
        except (FileNotFoundError, json.JSONDecodeError):
            return {"devices": {}, "transactions": [], "baseline_calibration": {}}
    
    def _save(self, data):
        """Save database to file"""
        with open(self.db_file, "w") as f:
            json.dump(data, f, indent=2)
    
    def create_device(self, device_id, initial_balance=100.0):
        """Create a new device with initial balance"""
        data = self._load()
        
        if device_id in data["devices"]:
            return {"error": f"Device {device_id} already exists"}
        
        data["devices"][device_id] = {
            "balance": initial_balance,
            "created": datetime.utcnow().isoformat(),
            "active": True
        }
        if device_id not in data["baseline_calibration"]:
            data["baseline_calibration"][device_id] = {
                "started_at": None,
                "target_days": 7,
                "auditor_approved": False
            }
        self._save(data)
        return {"status": "success", "device_id": device_id, "balance": initial_balance}

    def start_baseline_calibration(self, device_id):
        data = self._load()

        if device_id not in data["devices"]:
            return {"error": f"Device {device_id} not found"}

        data["baseline_calibration"][device_id] = {
            "started_at": datetime.utcnow().isoformat(),
            "target_days": 7,
            "auditor_approved": False
        }
        self._save(data)
        return {
            "status": "success",
            "device_id": device_id,
            "calibration": data["baseline_calibration"][device_id]
        }

    def get_baseline_calibration(self, device_id):
        data = self._load()
        calibration = data.get("baseline_calibration", {}).get(device_id)
        if calibration:
            return calibration
        return {
            "started_at": None,
            "target_days": 7,
            "auditor_approved": False
        }
    
    def get_device_wallet(self, device_id):
        """Get wallet balance for a specific device"""
        data = self._load()
        if device_id not in data["devices"]:
            return None
        return data["devices"][device_id]
    
    def get_all_devices(self):
        """Get all devices"""
        data = self._load()
        return data["devices"]
    
    def update_device_balance(self, device_id, new_balance):
        """Update balance for a device"""
        data = self._load()
        
        if device_id not in data["devices"]:
            return {"error": f"Device {device_id} not found"}
        
        data["devices"][device_id]["balance"] = new_balance
        self._save(data)
        return {"status": "success", "device_id": device_id, "new_balance": new_balance}
    
    def add_transaction(self, device_id, transaction_data):
        """Record a transaction for a device (stores ALL sensor data from ESP32)"""
        data = self._load()
        
        transaction = {
            "device_id": device_id,
            "timestamp": datetime.utcnow().isoformat(),
            "emission_kg": transaction_data.get("emission_kg"),
            "adjusted_credits": transaction_data.get("adjusted_credits"),
            "credit_change": transaction_data.get("credit_change"),
            "wallet_balance": transaction_data.get("wallet_balance"),
            "co2_ppm": transaction_data.get("co2_ppm"),
            "air_quality_index": transaction_data.get("air_quality_index"),
            "power_watts": transaction_data.get("power_watts"),
            "energy_kwh": transaction_data.get("energy_kwh"),
            "gps": transaction_data.get("gps"),
            # ESP32 additional sensor data
            "voltage": transaction_data.get("voltage"),
            "current": transaction_data.get("current"),
            "temperature": transaction_data.get("temperature"),
            "humidity": transaction_data.get("humidity"),
            "mpu": transaction_data.get("mpu"),
            # Scope 1 - Direct CO2 Delta
            "scope1_kg": transaction_data.get("scope1_kg"),
            "delta_co2_ppm": transaction_data.get("delta_co2_ppm"),
            "baseline_co2_ppm": transaction_data.get("baseline_co2_ppm"),
            "co2_severity": transaction_data.get("co2_severity"),
            "penalty_factor": transaction_data.get("penalty_factor"),
            "nonfunctional_baseline_ppm": transaction_data.get("nonfunctional_baseline_ppm"),
            "functional_avg_ppm": transaction_data.get("functional_avg_ppm"),
            "emission_signature_ppm": transaction_data.get("emission_signature_ppm"),
            "ucl_co2_ppm": transaction_data.get("ucl_co2_ppm"),
            "baseline_status": transaction_data.get("baseline_status"),
            "calibration_day_count": transaction_data.get("calibration_day_count"),
            "calibration_target_days": transaction_data.get("calibration_target_days"),
            "calibration_progress_pct": transaction_data.get("calibration_progress_pct"),
            "calibration_state": transaction_data.get("calibration_state"),
            "auditor_approved": transaction_data.get("auditor_approved"),
            "auditor_status": transaction_data.get("auditor_status"),
            "calibration_started_at": transaction_data.get("calibration_started_at"),
            # Scope 2 - Electricity
            "scope2_kg": transaction_data.get("scope2_kg"),
            # Tamper and alert intelligence
            "ax_offset": transaction_data.get("ax_offset"),
            "ay_offset": transaction_data.get("ay_offset"),
            "az_offset": transaction_data.get("az_offset"),
            "motion_raw_g": transaction_data.get("motion_raw_g"),
            "motion_filtered_g": transaction_data.get("motion_filtered_g"),
            "motion_mean_g": transaction_data.get("motion_mean_g"),
            "motion_std_g": transaction_data.get("motion_std_g"),
            "motion_threshold_g": transaction_data.get("motion_threshold_g"),
            "sustained_motion_seconds": transaction_data.get("sustained_motion_seconds"),
            "sustained_motion_flag": transaction_data.get("sustained_motion_flag"),
            "baseline_tilt_deg": transaction_data.get("baseline_tilt_deg"),
            "tilt_deg": transaction_data.get("tilt_deg"),
            "tilt_change_deg": transaction_data.get("tilt_change_deg"),
            "tilt_change_flag": transaction_data.get("tilt_change_flag"),
            "motion_flag": transaction_data.get("motion_flag"),
            "motion_anomaly": transaction_data.get("motion_anomaly"),
            "location_flag": transaction_data.get("location_flag"),
            "ambient_drop_flag": transaction_data.get("ambient_drop_flag"),
            "emission_drop_flag": transaction_data.get("emission_drop_flag"),
            "behavior_mismatch_flag": transaction_data.get("behavior_mismatch_flag"),
            "tamper_risk": transaction_data.get("tamper_risk"),
            "expected_delta_ppm": transaction_data.get("expected_delta_ppm"),
            "current_delta_ppm": transaction_data.get("current_delta_ppm"),
            "disconnect_flag": transaction_data.get("disconnect_flag"),
            "gps_distance_m": transaction_data.get("gps_distance_m"),
            "tamper_alerts": transaction_data.get("tamper_alerts", []),
            "alerts": transaction_data.get("alerts", []),
            # Legacy compatibility
            "aq_factor": transaction_data.get("aq_factor"),
        }
        
        data["transactions"].append(transaction)
        self._save(data)
        return transaction
    
    def get_device_transactions(self, device_id, limit=100):
        """Get transaction history for a device"""
        data = self._load()
        transactions = [t for t in data["transactions"] if t["device_id"] == device_id]
        return sorted(transactions, key=lambda x: x["timestamp"], reverse=True)[:limit]

    def get_device_monthly_emissions(self, device_id, year=None, month=None):
        """Get total emission_kg for a device in a specific month (defaults to current UTC month)."""
        data = self._load()
        transactions = [t for t in data["transactions"] if t.get("device_id") == device_id]

        now = datetime.utcnow()
        year = year or now.year
        month = month or now.month

        total = 0.0
        for tx in transactions:
            ts = tx.get("timestamp")
            if not ts:
                continue
            try:
                dt = datetime.fromisoformat(ts)
            except Exception:
                continue

            if dt.year == year and dt.month == month:
                try:
                    total += float(tx.get("emission_kg") or 0.0)
                except (TypeError, ValueError):
                    pass

        return round(total, 3)
    
    def reset_device_balance(self, device_id, reset_to=100.0):
        """Reset device balance to initial value"""
        data = self._load()
        
        if device_id not in data["devices"]:
            return {"error": f"Device {device_id} not found"}
        
        data["devices"][device_id]["balance"] = reset_to
        self._save(data)
        return {"status": "success", "device_id": device_id, "balance": reset_to}
    
    def deactivate_device(self, device_id):
        """Deactivate a device"""
        data = self._load()
        
        if device_id not in data["devices"]:
            return {"error": f"Device {device_id} not found"}
        
        data["devices"][device_id]["active"] = False
        self._save(data)
        return {"status": "success", "device_id": device_id, "active": False}
    
    def get_stats(self):
        """Get overall statistics"""
        data = self._load()
        devices = data["devices"]
        transactions = data["transactions"]
        
        total_balance = sum(d["balance"] for d in devices.values())
        total_emissions = sum(t["emission_kg"] for t in transactions if t.get("emission_kg"))
        
        return {
            "total_devices": len(devices),
            "active_devices": sum(1 for d in devices.values() if d.get("active", True)),
            "total_balance": round(total_balance, 6),
            "total_transactions": len(transactions),
            "total_emissions_kg": round(total_emissions, 6)
        }
 