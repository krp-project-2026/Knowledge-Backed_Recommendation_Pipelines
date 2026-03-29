import logging

import numpy as np

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

def _robust_z(x: np.ndarray, eps: float = 1e-9) -> np.ndarray:
    med = float(np.median(x))
    mad = float(np.median(np.abs(x - med)))
    return 0.6745 * (x - med) /  max(mad, eps)

def _build_config(cfg:dict):
    if cfg is None:
        cfg = {}
    return {
        "missing_ratio_warn": cfg.get("missing_ratio_warn", 0.5),
        "dz_thresh": cfg.get("dz_thresh", 4.0),
        "z_thresh": cfg.get("z_thresh", 4.0),
        "min_points": cfg.get("min_points", 8),
        "flatline_range_thresh": cfg.get("flatline_range_thresh", 1e-6)
    }


class FermentationAnomalyDetector(AbstractArtifact):

    def __init__(self, cfgs: dict = None):
        super().__init__(logging.getLogger('FermentationAnomalyDetector'))
        self.cfgs = _build_config(cfgs)

    def run(self, payload: list) -> list:
        self.logger.info("Running AnomalyDetector")
        self.logger.info(f"Received payload: {payload}")

        if not payload:
            return []

        # Collect per-signal series (aligned by time index; missing values are None)
        signals = ["temperature", "sg", "ph", "o2", "conductivity", "pressure"]
        timestamps = [p.get("timestamp", "") for p in payload]
        series = {s: [] for s in signals}
        for p in payload:
            for s in signals:
                series[s].append(p.values.get(s))

        anomalies = self._get_anomalies(signals, series, timestamps)
        anomalies.sort(key=lambda e: e.severity,
                       reverse=True)  # sort by severity desc and cap
        return anomalies

    def _get_anomalies(self, _signals, _series, _timestamps):
        data = []
        for s in _signals:
            x_raw = _series[s]
            # Filter missing
            idx = [i for i, v in enumerate(x_raw) if v is not None and np.isfinite(v)]
            missing_ratio = 1.0 - (len(idx) / max(len(x_raw), 1))
            if missing_ratio >= self._cfg.get("missing_ratio_warn"):
                data.append({
                    "timestamp": _timestamps[-1],
                    "severity": min(1.0, missing_ratio),
                    "signals": [s],
                    "type": "Missing",
                    "explanation": f"Signal '{s}' is missing for {missing_ratio:.0%} of samples.",
                    "details": {"missing_ratio": missing_ratio}
                })

            if len(idx) < self._cfg["min_points"]:
                continue

            x = np.array([x_raw[i] for i in idx], dtype=float)
            t = [_timestamps[i] for i in idx]

            # Flatline detection
            x_range = float(np.max(x) - np.min(x))
            if x_range <= self._cfg["flatline_range_thresh"]:
                data.append({
                    "timestamp": t[-1],
                    "severity":0.7,
                    "signals":[s],
                    "type": "Flatline",
                    "explanation": f"Signal '{s}' appears flatlined (range={x_range:.3g}). Possible stuck sensor.",
                    "details": {"range": x_range, "n_points": len(x)}
                })
                continue

            # Spike detection on level
            z = _robust_z(x)
            spike_idx = np.where(np.abs(z) >= self._cfg["z_thresh"])[0]
            for j in spike_idx:
                sev = min(1.0, float(abs(z[j]) / (self._cfg["z_thresh"] * 2.0)))
                data.append({
                    "timestamp": t[j],
                    "severity": sev,
                    "signals":[s],
                    "type": "Spike",
                    "explanation": f"Spike detected in '{s}' (robust z={z[j]:.2f}).",
                    "details": {
                        "robust_z": float(z[j]),
                        "value": float(x[j])},
                })

            # Level-shift / abrupt change detection via first differences
            dx = np.diff(x)
            if len(dx) >= self._cfg["min_points"] - 1:
                dz = _robust_z(dx)
                shift_idx = np.where(np.abs(dz) >= self._cfg["dz_thresh"])[0]
                for j in shift_idx:
                    # j corresponds to change between x[j] -> x[j+1]
                    sev = min(1.0, float(abs(dz[j]) / (self._cfg["dz_thresh"] * 2.0)))
                    data.append({
                        "timestamp": t[j + 1],
                        "severity":sev,
                        "signals":[s],
                        "type":"LevelShift",
                        "explanation": f"Abrupt change detected in '{s}' (robust dz={dz[j]:.2f}).",
                        "details":{
                            "robust_dz": float(dz[j]),
                            "prev": float(x[j]),
                            "next": float(x[j + 1]),
                            "delta": float(dx[j]),
                        }
                    })

        return data