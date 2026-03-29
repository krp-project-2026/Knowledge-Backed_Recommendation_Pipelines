import logging
import os
import time

from fermentation_fmu import FermentationFmu
from modules.rabbitmq import RabbitMQProducer

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

RABBIT_HOST = os.getenv("RABBIT_HOST")
RABBIT_PORT = int(os.getenv("RABBIT_PORT", "5672"))
RABBIT_USERNAME = os.getenv("RABBIT_USERNAME")
RABBIT_PASSWORD = os.getenv("RABBIT_PASSWORD")
RABBIT_VHOST = os.getenv("RABBIT_VHOST", "/")
RABBIT_EXCHANGE_NAME = os.getenv("RABBIT_EXCHANGE_NAME", "KRP_AMQP")
RABBIT_EXCHANGE_TYPE = os.getenv("RABBIT_EXCHANGE_TYPE", "topic")
RABBIT_WRITE_QUEUE = os.getenv("RABBIT_WRITE_QUEUE")


class FMUOrchestrator(RabbitMQProducer):

    def __init__(self, cfgs: dict = None):
        self.logger = logging.getLogger("FMUOrchestrator")
        self.cfgs = cfgs or {
            'ip': RABBIT_HOST,
            'port': RABBIT_PORT,
            'username': RABBIT_USERNAME,
            'password': RABBIT_PASSWORD,
            'vhost': RABBIT_VHOST,
            'exchange_name': RABBIT_EXCHANGE_NAME,
            'exchange_type': RABBIT_EXCHANGE_TYPE
        }
        self.fmu = FermentationFmu()
        super().__init__(self.cfgs)

    def start(self, execution_interval=None) -> None:
        execution_interval = 30 if execution_interval is None else int(
            execution_interval)  # expressed in seconds
        counter = 0
        while True:
            try:
                start = time.time()
                data = self.fmu.run(counter)

                self.logger.debug(f"FMU data: {data}")
                self.send_message(queue_name=RABBIT_WRITE_QUEUE, message=data)
                self.logger.debug("Waiting for next execution cycle ...")
                elapsed = time.time() - start

                if elapsed > execution_interval:
                    execution_time = elapsed - execution_interval
                    self.logger.error(
                        f"Control step taking {execution_time}s more than specified interval {execution_interval}s. Please specify higher interval.")
                else:
                    time.sleep(execution_interval - elapsed)
                counter += 1
            except KeyboardInterrupt:
                self.logger.error("Caught KeyboardInterrupt")
                self.cleanup()

            except Exception as e:
                self.logger.error(f"Caught Exception: {e}")
                exit(0)

    def cleanup(self):
        self.logger.debug("RabbitMQ connection cleaning up.")
        self.close()


if __name__ == "__main__":
    orchestrator = FMUOrchestrator()
    orchestrator.start(30)
