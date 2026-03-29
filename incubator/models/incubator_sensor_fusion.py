import logging
import time
from typing import Any, Dict, List, Optional

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class IncubatorSensorFusion(AbstractArtifact):

    def __init__(self):
        super().__init__(logging.getLogger("IncubatorSensorFusion"))

    @staticmethod
    def _extract_from_mapping(m: Dict[str, Any], key: str) -> Optional[float]:
        v = m.get(key)
        if v is None:
            # try common variants
            v = m.get(key.lower())
        try:
            return float(v) if v is not None else None
        except Exception:
            return None

    @staticmethod
    def _coalesce(candidates: List[Optional[float]], default: float = 0.0) -> float:
        for c in candidates:
            if c is not None:
                return c
        return default

    def _normalize_payload(self, raw: Any) -> Dict[str, Any]:
        # If a list is provided, merge/choose the last item
        if isinstance(raw, list) and raw:
            # prefer last element but also try to merge if elements contain complementary keys
            payload = {}
            for item in raw:
                if isinstance(item, dict):
                    payload.update(item)
            # if after merging we still lack keys, take last
            payload = {**(raw[-1] if isinstance(raw[-1], dict) else {}), **payload}
        elif isinstance(raw, dict):
            payload = raw.copy()
        else:
            # unknown format
            payload = {"raw": raw}

        # Support nested telemetry containers
        for key in ("telemetry", "data", "payload", "sensors"):
            if isinstance(payload.get(key), dict):
                # merge nested telemetry into top level (top-level fields take precedence)
                nested = payload.pop(key)
                merged = {**nested, **payload}
                payload = merged

        # Extract primary sensors
        t1 = self._extract_from_mapping(payload, "t1")
        t2 = self._extract_from_mapping(payload, "t2")
        t3 = self._extract_from_mapping(payload, "t3")

        # Some sources provide a temperature array
        if (t1 is None or t2 is None or t3 is None) and isinstance(payload.get("temps"), (list, tuple)):
            temps = payload.get("temps")
            try:
                if len(temps) >= 3:
                    t1 = t1 if t1 is not None else float(temps[0])
                    t2 = t2 if t2 is not None else float(temps[1])
                    t3 = t3 if t3 is not None else float(temps[2])
            except Exception:
                pass

        # Some sources provide a single 't' value
        if t1 is None and payload.get("t") is not None:
            try:
                tval = float(payload.get("t"))
                t1 = t1 or tval
                t2 = t2 or tval
                t3 = t3 or tval
            except Exception:
                pass

        # Actuators / control flags
        heater = self._coalesce([
            self._extract_from_mapping(payload, "heater"),
            self._extract_from_mapping(payload, "heater_on"),
            self._extract_from_mapping(payload, "heater_power"),
        ], default=0.0)

        fan = self._coalesce([
            self._extract_from_mapping(payload, "fan"),
            self._extract_from_mapping(payload, "fan_on"),
            self._extract_from_mapping(payload, "fan_speed"),
        ], default=0.0)

        # timestamp
        ts = payload.get("time") or payload.get("timestamp") or payload.get("ts")
        try:
            ts = float(ts) if ts is not None else time.time()
        except Exception:
            ts = time.time()

        # Build normalized dict, ensure no Nones
        return {
            "t1": float(t1) if t1 is not None else 0.0,
            "t2": float(t2) if t2 is not None else 0.0,
            "t3": float(t3) if t3 is not None else 0.0,
            "heater": float(heater),
            "fan": float(fan),
            "time": ts,
            "source": payload.get("source", "unknown"),
            "raw": payload,
        }

    def run(self, payload: Any) -> Dict[str, Any]:
        t0 = time.perf_counter()
        self.logger.debug(f"Running IncubatorSensorFusion with payload: {payload}")

        try:
            fused = self._normalize_payload(payload)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            fused["latency_ms"] = latency_ms
            return fused
        except Exception as e:
            self.logger.error(f"Sensor fusion failed: {e}")
            return {"error": str(e), "latency_ms": (time.perf_counter() - t0) * 1000.0}
