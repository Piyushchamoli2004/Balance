# carbon_calculator.py
import datetime
import math

# Grid Emission Factor (India avg - CEA 2023)
EF = {'electricity_kwh': 0.85}

# ============================================================
# BASELINE CO2
# ============================================================
# Global outdoor average CO2: ~420 ppm (NOAA 2024)
# This is the universal baseline - no learning needed
# Industries ADD on top of this baseline
# Delta = Sensor Reading - 420 = Industry's direct contribution
# ============================================================

BASELINE_CO2 = 420  # ppm - global outdoor average (fixed)
DEFAULT_UCL_MARGIN_PPM = 120
MPU_G_REF = 16384.0

EXP_MEM = {
    "co2_readings": [],
    "experiment_baseline": 420.0
}


def _safe_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_iso(ts):
    try:
        if not ts:
            return None

        if isinstance(ts, datetime.datetime):
            dt = ts
        else:
            text = str(ts)
            # Accept RFC3339 UTC suffix used by ESP32 payloads.
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            dt = datetime.datetime.fromisoformat(text)

        # Normalize to naive UTC across the pipeline.
        if dt.tzinfo is not None:
            dt = dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        return dt
    except Exception:
        return None


def _haversine_meters(lat1, lon1, lat2, lon2):
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _sort_transactions_by_time(recent_transactions):
    sorted_items = []
    for tx in recent_transactions or []:
        ts = _parse_iso(tx.get("timestamp"))
        if ts:
            sorted_items.append((ts, tx))
    sorted_items.sort(key=lambda x: x[0])
    return sorted_items


def _extract_mpu_axes(mpu):
    mpu = mpu if isinstance(mpu, dict) else {}
    ax = _safe_float(mpu.get("ax", mpu.get("accel_x", 0.0)), 0.0)
    ay = _safe_float(mpu.get("ay", mpu.get("accel_y", 0.0)), 0.0)
    az = _safe_float(mpu.get("az", mpu.get("accel_z", 0.0)), 0.0)
    return ax, ay, az


def _compute_motion_g(ax_corr, ay_corr, az_corr):
    mag_g = math.sqrt(ax_corr * ax_corr + ay_corr * ay_corr + az_corr * az_corr) / MPU_G_REF
    return abs(mag_g - 1.0)


def _compute_tilt_deg(ax_corr, ay_corr, az_corr):
    denom = math.sqrt((ay_corr * ay_corr) + (az_corr * az_corr)) + 1e-6
    return math.degrees(math.atan2(ax_corr, denom))


def _median(values):
    vals = sorted(values)
    if not vals:
        return 0.0
    n = len(vals)
    m = n // 2
    if n % 2 == 1:
        return vals[m]
    return (vals[m - 1] + vals[m]) / 2.0


def _compute_baseline_metrics(current_co2_ppm, timestamp, recent_transactions, calibration_started_at=None):
    target_days = 7
    valid_co2 = []
    non_functional_co2 = []
    functional_co2 = []
    non_functional_days = set()

    calibration_start_dt = _parse_iso(calibration_started_at) if calibration_started_at else None
    now_dt = _parse_iso(timestamp) or datetime.datetime.utcnow()

    for tx in recent_transactions or []:
        tx_ts = _parse_iso(tx.get("timestamp"))
        if calibration_start_dt and tx_ts and tx_ts < calibration_start_dt:
            continue

        co2 = _safe_float(tx.get("co2_ppm"), 0)
        if co2 <= 0:
            continue

        valid_co2.append(co2)
        if tx_ts and (now_dt - tx_ts).days > target_days:
            continue

        tx_power = _safe_float(tx.get("power", tx.get("power_watts", 0)), 0.0)
        tx_voltage = _safe_float(tx.get("voltage", 0), 0.0)
        
        if tx_power <= 0.0 or tx_voltage < 10.0:
            non_functional_co2.append(co2)
            if tx_ts:
                non_functional_days.add(tx_ts.date().isoformat())
        else:
            functional_co2.append(co2)

    non_func_baseline = (
        sum(non_functional_co2) / len(non_functional_co2)
        if non_functional_co2 else BASELINE_CO2
    )
    functional_avg = (
        sum(functional_co2) / len(functional_co2)
        if functional_co2 else _safe_float(current_co2_ppm, BASELINE_CO2)
    )

    delta_from_nonfunc = max(_safe_float(current_co2_ppm) - non_func_baseline, 0.0)
    ucl = non_func_baseline + max(DEFAULT_UCL_MARGIN_PPM, non_func_baseline * 0.2)

    if _safe_float(current_co2_ppm) >= ucl:
        baseline_status = "CRITICAL"
    elif _safe_float(current_co2_ppm) >= (ucl * 0.9):
        baseline_status = "WARNING"
    else:
        baseline_status = "NORMAL"

    calibration_day_count = min(len(non_functional_days), target_days)
    calibration_progress_pct = round((calibration_day_count / target_days) * 100.0, 1)
    auditor_approved = calibration_day_count >= target_days

    if calibration_day_count < target_days:
        calibration_state = "PENDING"
    else:
        calibration_state = "COMPLETED"

    return {
        "nonfunctional_baseline_ppm": round(non_func_baseline, 2),
        "functional_avg_ppm": round(functional_avg, 2),
        "emission_signature_ppm": round(delta_from_nonfunc, 2),
        "ucl_co2_ppm": round(ucl, 2),
        "baseline_status": baseline_status,
        "history_samples": len(valid_co2),
        "calibration_day_count": calibration_day_count,
        "calibration_target_days": target_days,
        "calibration_progress_pct": calibration_progress_pct,
        "calibration_state": calibration_state,
        "auditor_approved": auditor_approved,
        "auditor_status": "APPROVED" if auditor_approved else "PENDING",
        "calibration_started_at": calibration_started_at,
    }


def _compute_tamper_and_alerts(sensor_data, timestamp, recent_transactions, baseline_metrics):
    alerts = []
    tamper_alerts = []

    power = _safe_float(sensor_data.get("power", sensor_data.get("power_watts", 0)), 0.0)
    co2_ppm = _safe_float(sensor_data.get("co2_ppm"), 0.0)
    temperature = _safe_float(sensor_data.get("temperature"), 0.0)
    current_ts = _parse_iso(timestamp) or datetime.datetime.utcnow()
    sorted_history = _sort_transactions_by_time(recent_transactions)

    # ---------- Step 1: bias calibration from history ----------
    mpu_history = []
    for ts, tx in sorted_history[-400:]:
        tx_mpu = tx.get("mpu")
        if not isinstance(tx_mpu, dict):
            continue
        ax_h, ay_h, az_h = _extract_mpu_axes(tx_mpu)
        mpu_history.append((ts, ax_h, ay_h, az_h, tx))

    if len(mpu_history) >= 20:
        ax_offset = sum(x[1] for x in mpu_history) / len(mpu_history)
        ay_offset = sum(x[2] for x in mpu_history) / len(mpu_history)
        az_offset = (sum(x[3] for x in mpu_history) / len(mpu_history)) - MPU_G_REF
    else:
        ax_offset = 0.0
        ay_offset = 0.0
        az_offset = 0.0

    ax_raw, ay_raw, az_raw = _extract_mpu_axes(sensor_data.get("mpu"))
    ax_corr = ax_raw - ax_offset
    ay_corr = ay_raw - ay_offset
    az_corr = az_raw - az_offset

    # ---------- Step 2 + 3: magnitude and low-pass filter ----------
    motion_raw_g = _compute_motion_g(ax_corr, ay_corr, az_corr)
    previous_filtered = 0.0
    if sorted_history:
        previous_filtered = _safe_float(sorted_history[-1][1].get("motion_filtered_g"), motion_raw_g)
    alpha = 0.15
    motion_filtered_g = (alpha * motion_raw_g) + ((1 - alpha) * previous_filtered)

    # ---------- Step 4: baseline noise and 3-sigma threshold ----------
    motion_samples = []
    for _, _, _, _, tx in mpu_history[-120:]:
        sample_value = tx.get("motion_filtered_g")
        if sample_value is None:
            tx_mpu = tx.get("mpu")
            sx, sy, sz = _extract_mpu_axes(tx_mpu)
            sx -= ax_offset
            sy -= ay_offset
            sz -= az_offset
            sample_value = _compute_motion_g(sx, sy, sz)
        motion_samples.append(_safe_float(sample_value, 0.0))

    if motion_samples:
        mean_motion = sum(motion_samples) / len(motion_samples)
        variance = sum((m - mean_motion) ** 2 for m in motion_samples) / len(motion_samples)
        std_motion = math.sqrt(variance)
    else:
        mean_motion = 0.02
        std_motion = 0.01

    motion_threshold_g = max(0.05, min(0.15, mean_motion + (3.0 * std_motion)))

    # sustained movement window (>3s)
    series = []
    for ts, tx in sorted_history[-20:]:
        val = _safe_float(tx.get("motion_filtered_g"), None)
        if val is None:
            continue
        series.append((ts, val))
    series.append((current_ts, motion_filtered_g))

    sustained_motion_seconds = 0.0
    if series and series[-1][1] > motion_threshold_g:
        end_ts = series[-1][0]
        start_ts = end_ts
        for i in range(len(series) - 2, -1, -1):
            ts_i, val_i = series[i]
            if val_i <= motion_threshold_g:
                break
            if (start_ts - ts_i).total_seconds() > 8.0:
                break
            start_ts = ts_i
        sustained_motion_seconds = max((end_ts - start_ts).total_seconds(), 0.0)

    sustained_motion_flag = sustained_motion_seconds >= 3.0

    # orientation/tilt change
    current_tilt_deg = _compute_tilt_deg(ax_corr, ay_corr, az_corr)
    stable_tilt_values = []
    for _, _, _, _, tx in mpu_history[-120:]:
        if _safe_float(tx.get("motion_filtered_g"), 0.0) <= motion_threshold_g:
            tx_ax, tx_ay, tx_az = _extract_mpu_axes(tx.get("mpu"))
            stable_tilt_values.append(
                _compute_tilt_deg(tx_ax - ax_offset, tx_ay - ay_offset, tx_az - az_offset)
            )
    baseline_tilt_deg = _median(stable_tilt_values) if stable_tilt_values else current_tilt_deg
    tilt_change_deg = abs(current_tilt_deg - baseline_tilt_deg)
    tilt_change_flag = tilt_change_deg >= 15.0

    motion_anomaly = sustained_motion_flag and (motion_filtered_g > motion_threshold_g or tilt_change_flag)
    motion_flag = motion_filtered_g > motion_threshold_g

    gps = sensor_data.get("gps") if isinstance(sensor_data.get("gps"), dict) else {}
    gps_valid = bool(gps.get("valid"))
    curr_lat = _safe_float(gps.get("lat"), 0.0)
    curr_lon = _safe_float(gps.get("lon"), 0.0)

    install_lat = 0.0
    install_lon = 0.0
    for tx in reversed(recent_transactions or []):
        tx_gps = tx.get("gps") if isinstance(tx.get("gps"), dict) else {}
        if tx_gps.get("valid"):
            install_lat = _safe_float(tx_gps.get("lat"), 0.0)
            install_lon = _safe_float(tx_gps.get("lon"), 0.0)
            if install_lat != 0.0 or install_lon != 0.0:
                break

    distance_m = 0.0
    location_flag = False
    if gps_valid and (install_lat != 0.0 or install_lon != 0.0):
        distance_m = _haversine_meters(curr_lat, curr_lon, install_lat, install_lon)
        location_flag = distance_m > 50.0

    # Context mismatch signals
    non_func_baseline = _safe_float(baseline_metrics.get("nonfunctional_baseline_ppm"), BASELINE_CO2)
    current_delta = max(co2_ppm - non_func_baseline, 0.0)
    recent_delta_samples = []
    for _, tx in sorted_history[-50:]:
        d = _safe_float(tx.get("emission_signature_ppm", tx.get("delta_co2_ppm", 0.0)), 0.0)
        if d > 0:
            recent_delta_samples.append(d)
    expected_delta = _median(recent_delta_samples) if recent_delta_samples else max(
        _safe_float(baseline_metrics.get("functional_avg_ppm"), co2_ppm) - non_func_baseline,
        0.0,
    )

    ambient_drop_flag = co2_ppm <= 450.0
    emission_drop_flag = expected_delta >= 30.0 and current_delta < (0.35 * expected_delta)
    behavior_mismatch_flag = power > 10.0 and ambient_drop_flag

    tamper_risk = motion_anomaly and (emission_drop_flag or location_flag or behavior_mismatch_flag)
    disconnect_flag = power <= 0 and not motion_anomaly

    if tamper_risk:
        reasons = []
        if emission_drop_flag:
            reasons.append("emission_delta_drop")
        if location_flag:
            reasons.append("location_shift")
        if behavior_mismatch_flag:
            reasons.append("behavior_mismatch")
        tamper_alerts.append({
            "type": "PROBABLE_TAMPER",
            "severity": "critical",
            "message": f"Motion anomaly with context mismatch ({', '.join(reasons)}).",
            "timestamp": timestamp,
        })
    elif motion_anomaly:
        tamper_alerts.append({
            "type": "MOTION_ANOMALY",
            "severity": "warning",
            "message": "Sustained movement detected; monitoring for context mismatch.",
            "timestamp": timestamp,
        })

    if location_flag:
        tamper_alerts.append({
            "type": "LOCATION_TAMPER",
            "severity": "critical",
            "message": f"Device location shifted by {distance_m:.1f}m from installation point.",
            "timestamp": timestamp,
        })

    if disconnect_flag:
        tamper_alerts.append({
            "type": "POTENTIAL_DISCONNECT",
            "severity": "warning",
            "message": "Power dropped to zero without motion; possible sensor disconnect.",
            "timestamp": timestamp,
        })

    if temperature >= 45:
        alerts.append({
            "type": "TEMPERATURE_HIGH",
            "severity": "critical",
            "message": f"Temperature critical at {temperature:.1f}C.",
            "timestamp": timestamp,
        })
    elif temperature >= 38:
        alerts.append({
            "type": "TEMPERATURE_WARNING",
            "severity": "warning",
            "message": f"Temperature elevated at {temperature:.1f}C.",
            "timestamp": timestamp,
        })

    if behavior_mismatch_flag:
        alerts.append({
            "type": "BEHAVIOR_MISMATCH",
            "severity": "warning",
            "message": "Environmental inconsistency detected.",
            "timestamp": timestamp,
        })

    if baseline_metrics["baseline_status"] == "CRITICAL":
        alert_type = "BASELINE_UCL_EXCEEDED_POISONING" if power > 0.0 else "BASELINE_UCL_EXCEEDED"
        alerts.append({
            "type": alert_type,
            "severity": "critical",
            "message": (
                f"CO2 {co2_ppm:.0f} ppm exceeded UCL {baseline_metrics['ucl_co2_ppm']:.0f} ppm."
            ),
            "timestamp": timestamp,
        })
    elif baseline_metrics["baseline_status"] == "WARNING":
        alerts.append({
            "type": "BASELINE_UCL_APPROACHING",
            "severity": "warning",
            "message": (
                f"CO2 {co2_ppm:.0f} ppm approaching UCL {baseline_metrics['ucl_co2_ppm']:.0f} ppm."
            ),
            "timestamp": timestamp,
        })

    all_alerts = tamper_alerts + alerts
    return {
        "ax_offset": round(ax_offset, 2),
        "ay_offset": round(ay_offset, 2),
        "az_offset": round(az_offset, 2),
        "motion_raw_g": round(motion_raw_g, 5),
        "motion_filtered_g": round(motion_filtered_g, 5),
        "motion_mean_g": round(mean_motion, 5),
        "motion_std_g": round(std_motion, 5),
        "motion_threshold_g": round(motion_threshold_g, 5),
        "sustained_motion_seconds": round(sustained_motion_seconds, 2),
        "sustained_motion_flag": sustained_motion_flag,
        "baseline_tilt_deg": round(baseline_tilt_deg, 2),
        "tilt_deg": round(current_tilt_deg, 2),
        "tilt_change_deg": round(tilt_change_deg, 2),
        "tilt_change_flag": tilt_change_flag,
        "motion_flag": motion_flag,
        "motion_anomaly": motion_anomaly,
        "location_flag": location_flag,
        "ambient_drop_flag": ambient_drop_flag,
        "emission_drop_flag": emission_drop_flag,
        "behavior_mismatch_flag": behavior_mismatch_flag,
        "tamper_risk": tamper_risk,
        "expected_delta_ppm": round(expected_delta, 2),
        "current_delta_ppm": round(current_delta, 2),
        "disconnect_flag": disconnect_flag,
        "gps_distance_m": round(distance_m, 2),
        "tamper_alerts": tamper_alerts,
        "alerts": all_alerts,
    }


def calculate_scope1(co2_ppm, baseline_ppm=420.0):
    """
    Scope 1: Direct CO2 emission from sensor delta.
    
    Delta = Current Reading - baseline_ppm
    Higher delta = more direct pollution = higher penalty
    """
    if co2_ppm is None or co2_ppm <= 0:
        return {
            "delta_ppm": 0, "baseline_ppm": baseline_ppm,
            "severity": "NO_DATA", "penalty_factor": 1.0, "scope1_kg": 0.0
        }
    
    delta = max(co2_ppm - baseline_ppm, 0)
    
    if delta <= 100:
        severity = "EXCELLENT"
        penalty_factor = 1.0
    elif delta <= 300:
        severity = "GOOD"
        penalty_factor = 1.2
    elif delta <= 600:
        severity = "MODERATE"
        penalty_factor = 1.5
    elif delta <= 1500:
        severity = "HIGH"
        penalty_factor = 2.5
    elif delta <= 3000:
        severity = "VERY_HIGH"
        penalty_factor = 4.0
    else:
        severity = "CRITICAL"
        penalty_factor = 5.0
    
    scope1_kg = 0.0
    
    return {
        "delta_ppm": round(delta, 1),
        "baseline_ppm": baseline_ppm,
        "operational_ppm": co2_ppm,
        "severity": severity,
        "penalty_factor": penalty_factor,
        "scope1_kg": round(scope1_kg, 6)
    }


def calculate_sensor_emission(
    sensor_data,
    wallet_balance,
    recent_transactions=None,
    calibration_started_at=None,
    experiment_mode=False,
    experiment_phase="IDLE"
):
    """
    Full carbon credit calculation:
    Scope 1 (Direct):  CO2 delta from MH-Z19C sensor
    Scope 2 (Indirect): Electricity from PZEM sensor
    Total = Scope1_kg + (Scope2_kg x penalty_factor)
    """
    try:
        voltage = float(sensor_data.get('voltage', 0))
        current = float(sensor_data.get('current', 0))
        power = float(sensor_data.get('power', voltage * current))
        duration_hr = float(sensor_data.get('duration_hr', 1/3600))
        gps = sensor_data.get('gps', {"lat": 0.0, "lon": 0.0})
        timestamp = sensor_data.get('timestamp', datetime.datetime.utcnow().isoformat())
        device_id = sensor_data.get('device_id', 'unknown')
        co2_ppm = sensor_data.get('co2_ppm')
        temperature = sensor_data.get('temperature')
        humidity = sensor_data.get('humidity')

        # PZEM-004T hardware quirk: when AC supply is removed —
        #   • Voltage correctly drops to 0V immediately
        #   • Current shows ~0.045A phantom from CT coil electromagnetic noise
        #   • Power holds its last computed register value (doesn't zero with voltage)
        # On Indian 230V mains, any voltage below 10V means the circuit is open.
        # Zero out current and power when voltage is below the minimum threshold.
        PZEM_MIN_VOLTAGE = 10.0  # V — anything lower = no live AC supply
        if voltage < PZEM_MIN_VOLTAGE:
            current = 0.0
            power = 0.0

        # ======= SCOPE 2: Electricity Emission =======
        energy_kwh = (power * duration_hr) / 1000
        scope2_kg = energy_kwh * EF['electricity_kwh']

        if experiment_mode:
            if experiment_phase == "BASELINE":
                if co2_ppm > 0:
                    EXP_MEM["co2_readings"].append(co2_ppm)
                    # Keep last N readings, e.g. 50
                    EXP_MEM["co2_readings"] = EXP_MEM["co2_readings"][-50:]
                    EXP_MEM["experiment_baseline"] = sum(EXP_MEM["co2_readings"]) / len(EXP_MEM["co2_readings"])
                active_baseline = EXP_MEM["experiment_baseline"]
                baseline_metrics = _compute_baseline_metrics(co2_ppm, timestamp, recent_transactions or [], calibration_started_at)
            elif experiment_phase == "FUNCTIONAL":
                active_baseline = EXP_MEM["experiment_baseline"]
                baseline_metrics = _compute_baseline_metrics(co2_ppm, timestamp, recent_transactions or [], calibration_started_at)
            elif experiment_phase == "ATTACK":
                active_baseline = EXP_MEM["experiment_baseline"]
                # DO NOT recompute baseline_metrics as per requirements, but we need the dict structure
                baseline_metrics = {
                    "nonfunctional_baseline_ppm": active_baseline,
                    "functional_avg_ppm": co2_ppm,
                    "emission_signature_ppm": max(co2_ppm - active_baseline, 0),
                    "ucl_co2_ppm": active_baseline + 120,
                    "baseline_status": "NORMAL",
                    "history_samples": len(EXP_MEM["co2_readings"]),
                    "calibration_day_count": 0,
                    "calibration_target_days": 7,
                    "calibration_progress_pct": 100.0,
                    "calibration_state": "COMPLETED",
                    "auditor_approved": True,
                    "auditor_status": "APPROVED",
                    "calibration_started_at": calibration_started_at,
                }
            else:
                baseline_metrics = _compute_baseline_metrics(co2_ppm, timestamp, recent_transactions or [], calibration_started_at)
                active_baseline = baseline_metrics.get("nonfunctional_baseline_ppm", BASELINE_CO2)
        else:
            baseline_metrics = _compute_baseline_metrics(
                co2_ppm,
                timestamp,
                recent_transactions or [],
                calibration_started_at,
            )
            active_baseline = baseline_metrics.get("nonfunctional_baseline_ppm", BASELINE_CO2)

        # ======= SCOPE 1: Direct CO2 (Delta) =======
        scope1 = calculate_scope1(co2_ppm, baseline_ppm=active_baseline)
        scope1_kg = scope1['scope1_kg']
        penalty_factor = scope1['penalty_factor']
        delta_ppm = scope1['delta_ppm']
        severity = scope1['severity']

        alert_metrics = _compute_tamper_and_alerts(
            sensor_data,
            timestamp,
            recent_transactions or [],
            baseline_metrics,
        )

        # ======= TOTAL EMISSION =======
        total_emission_kg = scope1_kg + (scope2_kg * penalty_factor)
        credit_change = -total_emission_kg
        new_wallet_balance = wallet_balance + credit_change

        message = (
            f"Device {device_id}: "
            f"Scope1={scope1_kg:.6f}kg (delta{delta_ppm}ppm above {active_baseline:.1f}) "
            f"+ Scope2={scope2_kg:.6f}kg x {penalty_factor:.1f}x "
            f"= {total_emission_kg:.6f}kg CO2e [{severity}]"
        )

        return {
            "device_id": device_id,
            "timestamp": timestamp,
            "power_watts": round(power, 2),
            "energy_kwh": round(energy_kwh, 6),
            "temperature": temperature,
            "humidity": humidity,

            # Scope 1 - Direct CO2
            "scope1_kg": round(scope1_kg, 6),
            "delta_co2_ppm": round(delta_ppm, 1),
            "baseline_co2_ppm": active_baseline,
            "co2_severity": severity,
            "nonfunctional_baseline_ppm": baseline_metrics["nonfunctional_baseline_ppm"],
            "functional_avg_ppm": baseline_metrics["functional_avg_ppm"],
            "emission_signature_ppm": baseline_metrics["emission_signature_ppm"],
            "ucl_co2_ppm": baseline_metrics["ucl_co2_ppm"],
            "baseline_status": baseline_metrics["baseline_status"],
            "history_samples": baseline_metrics["history_samples"],
            "calibration_day_count": baseline_metrics["calibration_day_count"],
            "calibration_target_days": baseline_metrics["calibration_target_days"],
            "calibration_progress_pct": baseline_metrics["calibration_progress_pct"],
            "calibration_state": baseline_metrics["calibration_state"],
            "auditor_approved": baseline_metrics["auditor_approved"],
            "auditor_status": baseline_metrics["auditor_status"],
            "calibration_started_at": baseline_metrics["calibration_started_at"],

            # Scope 2 - Electricity
            "scope2_kg": round(scope2_kg, 6),

            # Combined
            "emission_kg": round(total_emission_kg, 6),
            "penalty_factor": penalty_factor,
            "credit_change": round(credit_change, 6),
            "wallet_balance": round(new_wallet_balance, 6),

            # Raw sensor
            "co2_ppm": co2_ppm,
            "gps": gps,
            "message": message,
            "ax_offset": alert_metrics["ax_offset"],
            "ay_offset": alert_metrics["ay_offset"],
            "az_offset": alert_metrics["az_offset"],
            "motion_raw_g": alert_metrics["motion_raw_g"],
            "motion_filtered_g": alert_metrics["motion_filtered_g"],
            "motion_mean_g": alert_metrics["motion_mean_g"],
            "motion_std_g": alert_metrics["motion_std_g"],
            "motion_threshold_g": alert_metrics["motion_threshold_g"],
            "sustained_motion_seconds": alert_metrics["sustained_motion_seconds"],
            "sustained_motion_flag": alert_metrics["sustained_motion_flag"],
            "baseline_tilt_deg": alert_metrics["baseline_tilt_deg"],
            "tilt_deg": alert_metrics["tilt_deg"],
            "tilt_change_deg": alert_metrics["tilt_change_deg"],
            "tilt_change_flag": alert_metrics["tilt_change_flag"],
            "motion_flag": alert_metrics["motion_flag"],
            "motion_anomaly": alert_metrics["motion_anomaly"],
            "location_flag": alert_metrics["location_flag"],
            "ambient_drop_flag": alert_metrics["ambient_drop_flag"],
            "emission_drop_flag": alert_metrics["emission_drop_flag"],
            "behavior_mismatch_flag": alert_metrics["behavior_mismatch_flag"],
            "tamper_risk": alert_metrics["tamper_risk"],
            "expected_delta_ppm": alert_metrics["expected_delta_ppm"],
            "current_delta_ppm": alert_metrics["current_delta_ppm"],
            "disconnect_flag": alert_metrics["disconnect_flag"],
            "gps_distance_m": alert_metrics["gps_distance_m"],
            "tamper_alerts": alert_metrics["tamper_alerts"],
            "alerts": alert_metrics["alerts"],

            # Dashboard compatibility
            "aq_factor": penalty_factor,
            "adjusted_credits": round(total_emission_kg, 6),
            "note": "Scope1 (Direct CO2 Delta) + Scope2 (Electricity)",
            "praise": f"Credit: {credit_change:+.6f} | Balance: {new_wallet_balance:.3f}"
        }

    except Exception as e:
        return {"error": str(e)}