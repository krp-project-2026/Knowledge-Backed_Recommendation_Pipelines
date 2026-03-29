import logging
import time
from datetime import datetime

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class FermentationSensorDriftClassifier(AbstractArtifact):

    def __init__(self):
        super().__init__(logging.getLogger('FermentationSensorDriftClassifier'))

    def run(self, payload: list) -> dict:
        t0 = time.perf_counter()
        self.logger.debug("Running Sensor Drift Classifier")
        self.logger.debug(f"Received payload: {payload}")

        response = {}
        fields = ['yeast', 'o2', 'ethanol', 'carbohydrate']
        for field in fields:
            if field in payload:
                response[field] = self._detect_sensor_drift(field, payload)
        response["inference_time_ms"] = (time.perf_counter() - t0) * 1000.0
        response["timestamp"] = datetime.now().isoformat()

        return response

    @staticmethod
    def _detect_sensor_drift(sensor, payload: list) -> dict:
        t0 = time.perf_counter()
        data_points = [p.get(sensor) for p in payload if sensor in p]
        drift_flags, drift_score = {}, {}

        if len(data_points) >= 5:
            diff = (max(data_points) - min(data_points))
            drift_flags[sensor] = (diff < 0.002)  # suspiciously flat
            drift_score[sensor] = 0.8 if drift_flags[sensor] else 0.1
        else:
            drift_flags[sensor] = False
            drift_score[sensor] = 0.2

        return {
            "inference_time_ms": (time.perf_counter() - t0) * 1000.0,
            "drift_flags": drift_flags,
            "drift_score": drift_score
        }