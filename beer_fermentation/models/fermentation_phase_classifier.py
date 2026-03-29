import logging
from datetime import datetime

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class FermentationPhaseClassifier(AbstractArtifact):

    def __init__(self):
        super().__init__(logging.getLogger("FermentationPhaseClassifier"))

    def run(self, payload: list) -> dict:
        self.logger.info("Running Fermentation Phase Classifier")
        self.logger.info(f"Received payload: {payload}")

        phase = "Unknown"
        now = datetime.now().isoformat()
        if payload and len(payload) > 3:
            phase = "Stationary"
            data_points = [p.get("sg") for p in payload if "sg" in p]
            delta = data_points[-1] - data_points[0]
            if delta < -0.02:
                phase = "Exponential"
            elif abs(delta) < 0.002:
                phase = "Conditioning"

        return {"timestamp": now, "fermentation_phase": phase}