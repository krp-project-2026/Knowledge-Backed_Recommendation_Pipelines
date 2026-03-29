import logging
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Base class for all models/artifacts in the DT
class AbstractArtifact:

    def __init__(self, logger: logging.Logger = None):
        self.logger = logger

    def run(self, payload: dict | list | int | Any) -> Any:
        raise NotImplementedError(
            "Abstract method, implementation should be done at the model level")