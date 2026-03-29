import logging
import os
import time

from incubator_actuator_connector import IncubatorActuatorConnector
from incubator_adaptive_setpoint_controller import \
    IncubatorAdaptiveSetpointController
from incubator_anomaly_detector import IncubatorAnomalyDetector
from incubator_safety_monitor import IncubatorSafetyMonitor
from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

ACTUATOR_URL = os.getenv("ACTUATOR_URL", "http://localhost:8000")


class IncubatorReconfigurationWorkflow(AbstractArtifact):

    def __init__(self, max_latency_ms: float = 10000):
        super().__init__(logging.Logger("IncubatorReconfigurationWorkflow"))
        self.anomaly_detector = IncubatorAnomalyDetector()
        self.controller = IncubatorAdaptiveSetpointController()
        self.safety_monitor = IncubatorSafetyMonitor()
        self.actuator = IncubatorActuatorConnector(ACTUATOR_URL,
                                                   dry_run=True)  # Set dry_run=True for testing; change to False to enable actuation
        self.max_latency_ms = max_latency_ms  # Default to 10s

    def run(self, payload) -> dict:
        ctx = {}
        t0 = time.perf_counter()

        if isinstance(payload, list):
            payload = payload[0]

        # 1) detect anomaly
        anomaly = self.anomaly_detector.run(payload)

        # 2) control decision (always compute; you can gate on anomaly if desired)
        controller_input = dict(payload)
        controller_input["targets"] = ctx.get("targets", {"t_c": 37.0})
        controller_input["bounds"] = ctx.get("bounds",
                                             {"t_c_min": 35.0, "t_c_max": 39.0})
        decision = self.controller.run(controller_input)

        # 3) safety check + override
        safety_monitor_input = {"t1": payload.get("t1"),
                                "t2": payload.get("t2"),
                                "t3": payload.get("t3"),
                                "bounds": controller_input["bounds"],
                                "command": decision}
        safety = self.safety_monitor.run(safety_monitor_input)
        final_cmd = safety["override"] if safety[
                                              "override"] is not None else decision

        # 4) actuate
        actuator_command = self.actuator.run(final_cmd)

        e2e_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "anomaly": anomaly,
            "decision": decision,
            "safety": safety,
            "command": actuator_command,
            "end_to_end_latency_ms": e2e_ms,
            "within_latency_budget": e2e_ms <= self.max_latency_ms,
        }