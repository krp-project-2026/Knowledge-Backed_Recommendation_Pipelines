import logging
from datetime import datetime, timedelta

from modules.rabbitmq import RabbitMQClient

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

class FermentationCompletionEstimator(RabbitMQClient):

    def __init__(self):
        super().__init__(logging.getLogger('FermentationCompletionEstimator'))

    def _run(self, payload: list ) -> dict:
        self.logger.info("Running Fermentation Completion Estimator")
        self.logger.info(f"Received payload: {payload}")

        # remaining time inversely proportional to last observed SG drop
        sg_vals = [(p.get("timestamp"), p.get("sg")) for p in payload if "sg" in p]

        if len(sg_vals) < 2:
            rem = 24.0
            eta = datetime.now() + timedelta(hours=rem)
            return { "remaining_time": rem, "estimated_completion": eta.isoformat()}

        (t0, sg0), (t1, sg1) = sg_vals[-2], sg_vals[-1]
        dt_hours = max((t1 - t0).total_seconds() / 3600.0, 1e-6)
        rate = (sg1 - sg0) / dt_hours  # negative is progress
        rem = 12.0 if rate < -0.002 else 36.0
        eta = datetime.now() + timedelta(hours=rem)

        return {"remaining_time": rem, "estimated_completion": eta.isoformat() }