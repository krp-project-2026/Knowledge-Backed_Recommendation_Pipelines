import logging
import time

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

class IncubatorAdaptiveSetpointController(AbstractArtifact):

    def __init__(self):
        super().__init__(
            logging.getLogger("IncubatorAdaptiveSetpointController"))

    def run(self, payload: dict) -> dict:
        t0 = time.perf_counter()

        t1 = float(payload.get("t1", 0))
        t2 = float(payload.get("t2", 0))
        t3 = float(payload.get("t3", 0))

        targets = payload.get("targets", {})
        bounds = payload.get("bounds", {})
        t_target = float(targets.get("t_c", 37.0))
        t_min = float(bounds.get("t_min", 35.0))
        t_max = float(bounds.get("t_max", 39.0))

        # temperature control
        for i in range(1, 4):
            sensor_name = f"t{i}"
            if sensor_name not in payload:
                self.logger.warning(
                    f"Missing temperature reading: {sensor_name}")
                return {"heater": 0.0, "fan": 0.0,
                        "latency_ms": (time.perf_counter() - t0) * 1000.0}
        t_c = (t1 + t2 + t3) / 3.0
        e_t = (t_target - t_c)

        # fan for overshoot mitigation
        fan = 0.0
        if t_c > t_max:
            fan = 0.8
        elif t_c < t_min:
            fan = 0.0
        else:
            fan = 0.2

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "heater": 0,
            "fan": fan,
            "latency_ms": latency_ms
        }