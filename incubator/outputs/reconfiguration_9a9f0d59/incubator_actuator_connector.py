import logging
import time

import requests

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class IncubatorActuatorConnector(AbstractArtifact):

    def __init__(self, actuator_url, dry_run: bool = False):
        assert actuator_url, "Actuator URL is required"
        super().__init__(logging.getLogger("IncubatorSafetyMonitor"))
        self.actuator_url = actuator_url
        self.dry_run = bool(dry_run)

    def run(self, command: dict) -> dict:
        t0 = time.perf_counter()

        self.logger.info("Running IncubatorActuatorConnector")
        self.logger.debug(f"Received payload: {command}")

        payload = {
            "heater_on": bool(command.get("heater")),
            "fan_on": bool(command.get("fan")),
        }

        status = "dry_run"
        resp_code, r = 200, None
        if not self.dry_run:
            r = requests.post(f"{self.actuator_url}", json=payload)
            status = "ok" if r.ok else "error"
            resp_code = r.status_code

        latency_ms = (time.perf_counter() - t0) * 1000.0

        self.logger.info(f"IncubatorActuatorConnector return response: {r}")

        return {
            "status": status,
            "http_code": resp_code,
            "payload": payload,
            "latency": latency_ms
        }