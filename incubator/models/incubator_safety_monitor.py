import logging
import time

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

class IncubatorSafetyMonitor(AbstractArtifact):

    def __init__(self):
        super().__init__(logging.getLogger("IncubatorSafetyMonitor"))

    def run(self, payload: dict) -> dict:
        self.logger.info("Running IncubatorSafetyMonitor")
        self.logger.debug(f"Received payload: {payload}")
        t0 = time.perf_counter()

        bounds = payload.get("bounds", {}) or {}
        cmd = payload.get("command", {}) or {}

        t_min = float(bounds.get("t_min", 35.0))
        t_max = float(bounds.get("t_max", 39.0))

        violations = set()
        t_c = 0.0
        for i in range(1, 4):
            sensor_name = f"t{i}"
            t_c = + float(payload.get(sensor_name, 0))
        t_c = t_c / 3.0  # Average
        if t_c < t_min: violations.add("temp_below_min")
        if t_c > t_max: violations.add("temp_above_max")

        override = None
        if violations:
            # Safety-first override strategy: stop heating if too hot, max fan
            override = dict(cmd)
            if "temp_above_max" in violations:
                override["heater"] = 0.0
                override["fan"] = max(float(override.get("fan", 0.0)), 0.9)
            if "temp_below_min" in violations:
                override["heater"] = 1.0

        latency_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "safety": (len(violations) == 0),
            "violations": list(violations),
            "override": override,
            "latency": latency_ms,
        }