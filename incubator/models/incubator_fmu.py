import logging
import os
import time

import pandas as pd

from modules.artifacts import AbstractArtifact
from modules.utils import resource_file_path

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

TELEMETRY_FILE = os.getenv("TELEMETRY_FILE")

# Incubator FMU
class IncubatorFmu(AbstractArtifact):

    def __init__(self, cfgs: dict = None, file_path: str = None):
        super().__init__(logging.getLogger("IncubatorFMU"))
        self._file_path = file_path or TELEMETRY_FILE
        self.df = pd.read_csv(resource_file_path(self._file_path))
        self.df.reset_index(inplace=True)
        self.logger.info("IncubatorDynamicsFMU setup complete.")

    def run(self, payload=None) -> list:
        t0 = time.perf_counter()
        self.logger.info("Generate incubation data: ....")

        self.logger.info(f"Starting FMU ... for entry {payload}")

        data = self.df.iloc[[payload]]
        data = data.to_dict(orient='records')

        e2e_time = (time.perf_counter() - t0) * 1000.0
        self.logger.info(
            f"Returning record: {data}, e2e_response_time_ms: {e2e_time} ")
        return data
