import logging

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class FermentationAdaptiveSamplingController(AbstractArtifact):

    def __init__(self):
        super().__init__(
            logging.getLogger("FermentationAdaptiveSamplingController"))

    def run(self, payload: dict) -> dict:
        self.logger.info("Running Adaptive Sampling Controller")
        self.logger.info(f"Received payload: {payload}")

        # Simple policy: tighten sampling when in warning/critical
        fermentation_state = payload.get("state", "").lower()
        curr_interval = payload.get("current_sampling_interval", 30)

        if fermentation_state == "critical":
            new_interval = min(curr_interval, 10)
            reason = "Critical safety state: increase sampling frequency."

        elif fermentation_state == "warning":
            new_interval = min(curr_interval, 30)
            reason = "Warning state: moderately increase sampling frequency."

        else:
            new_interval = max(curr_interval, 60)
            reason = "Normal state: reduce sampling frequency to conserve resources."

        return {
            "new_sampling_interval": new_interval,
            "reason": reason
        }