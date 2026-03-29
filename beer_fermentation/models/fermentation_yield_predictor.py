import logging
import os
import time
from datetime import datetime

import joblib
import numpy as np

from modules.artifacts import AbstractArtifact
from modules.utils import resource_file_path

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

PREDICTOR_MODEL_FILE = os.getenv("PREDICTOR_MODEL_FILE")


# Fermentation Yield
class FermentationYieldPredictor(AbstractArtifact):

    def __init__(self):
        super().__init__(logging.getLogger('FermentationYieldPredictor'))
        self.model = joblib.load(resource_file_path(PREDICTOR_MODEL_FILE))

    def run(self, payload: list) -> dict:
        t0 = time.perf_counter()
        self.logger.info("Running Next Step Yield Prediction")
        self.logger.debug(f"Received payload: {payload}")

        x = []
        if not payload:
            self.logger.info("No data points in the payload.")
            predicted = []
        else:
            for p in payload:
                x.append([
                    float(p.get("yeast", 0.0)),
                    float(p.get("carbohydrate", 0.0)),
                    float(p.get("ethanol", 0.0)),
                    float(p.get("o2", 0.0))
                ])
            predicted = self.model.predict(np.array(x)).tolist()

        return {
            "inference_time_ms": (time.perf_counter() - t0) * 1000.0,
            "timestamp": datetime.now().isoformat(),
            "predicted": predicted
        }
