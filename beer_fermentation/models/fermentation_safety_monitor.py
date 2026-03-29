import logging
from datetime import datetime

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class FermentationSafetyMonitoringClassifier(AbstractArtifact):

    def __init__(self):
        super().__init__(
            logging.getLogger("FermentationSafetyMonitoringClassifier"))

    def run(self, payload: dict) -> dict:
        self.logger.info("Running Safety Monitor Classifier")
        self.logger.info(f"Received payload: {payload}")
        alert = {
            "level": "Stable",
            "message": "All parameters within safe limits.",
            "timestamp": datetime.now().isoformat()
        }

        try:
            assert "pressure" in payload, "Pressure data missing in payload."

            if payload["pressure"] >= 8.0:
                alert["level"] = "Critical"
                alert["message"] = "Pressure exceeds 8 bar shutdown threshold."

            elif payload["pressure"] >= 7.0:
                alert["level"] = "Warning"
                alert["message"] = "Pressure at/above operational limit (7 bar)."

        except Exception as e:
            self._logger.error(f"Error in Safety Monitoring Classifier: {e}")
            alert["level"] = "Unknown"
            alert["message"] = f"Error processing data: {e}"

        return alert