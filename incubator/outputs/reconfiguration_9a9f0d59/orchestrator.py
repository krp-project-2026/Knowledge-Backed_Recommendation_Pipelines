from __future__ import annotations

import logging
import os
import time

from incubator_reconfiguration_workflow import IncubatorReconfigurationWorkflow
from modules.artifacts import AbstractArtifact
from modules.rabbitmq import RabbitMQClient

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

RABBIT_HOST = os.getenv("RABBIT_HOST")
RABBIT_PORT = int(os.getenv("RABBIT_PORT"))
RABBIT_USERNAME = os.getenv("RABBIT_USERNAME")
RABBIT_PASSWORD = os.getenv("RABBIT_PASSWORD")
RABBIT_VHOST = os.getenv("RABBIT_VHOST")
RABBIT_EXCHANGE_NAME = os.getenv("RABBIT_EXCHANGE_NAME")
RABBIT_EXCHANGE_TYPE = os.getenv("RABBIT_EXCHANGE_TYPE")
RABBIT_READ_QUEUE = os.getenv("RABBIT_READ_QUEUE")
RABBIT_WRITE_QUEUE = os.getenv("RABBIT_WRITE_QUEUE")


class ModelOrchestrator(RabbitMQClient):

    def __init__(self, _artifact: AbstractArtifact, cfgs: dict = None):
        assert _artifact is not None, "Artifact not set!"
        self.cfgs = cfgs or {
            'ip': RABBIT_HOST,
            'port': RABBIT_PORT,
            'username': RABBIT_USERNAME,
            'password': RABBIT_PASSWORD,
            'vhost': RABBIT_VHOST,
            'exchange_name': RABBIT_EXCHANGE_NAME,
            'exchange_type': RABBIT_EXCHANGE_TYPE
        }
        self.artifact = _artifact
        super().__init__(logging.getLogger("RabbitMQContainerConnector"), self.cfgs)
        super().setup(RABBIT_READ_QUEUE, RABBIT_READ_QUEUE)
        self.rabbitmq.declare_local_queue(RABBIT_WRITE_QUEUE,
                                          RABBIT_WRITE_QUEUE)

    def data_in(self, channel, method, properties, data):
        t0 = time.perf_counter()
        if method.routing_key == RABBIT_READ_QUEUE:
            self.logger.debug(f"Received data: {data}")

            results = {
                "data": self.artifact.run(data),
                "e2e_response_time_ms": (time.perf_counter() - t0) * 1000.0
            }

            self.rabbitmq.send_message(RABBIT_WRITE_QUEUE, results)
        else:
            self.logger.error(f"Unknown routing key: {method.routing_key}.")

if __name__ == "__main__":
    orchestrator = ModelOrchestrator(IncubatorReconfigurationWorkflow(), None)
    orchestrator.start()
