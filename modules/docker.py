import logging
import os
import subprocess
import time

import docker
from docker.errors import NotFound, APIError

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class DockerService:

    def __init__(self):
        self.logger = logging.getLogger("DockerService")
        self.compose_up_cmd = "docker compose up --detach --build --force-recreate"

    def _ready_container(self, directory: str, sleep_time: int,
        max_retry_attempts: int, log_filename: str, test_connection_function):

        self.logger.debug(
            f"Logs will be stored in: {os.path.abspath(log_filename)}")

        with open(log_filename, 'wt') as log_file:
            self.logger.info(f"Running docker-compose command: {self.compose_up_cmd}")

            proc = subprocess.run(self.compose_up_cmd, cwd=directory, shell=True, stdout=log_file)
            if proc.returncode == 0:
                self.logger.info("docker-compose successful.")

            else:
                self.logger.info(f"docker-composed failed: {str(proc.returncode)}")
                return None
            attempts = max_retry_attempts
            service_ready = False
            while service_ready is False and attempts > 0:
                if test_connection_function is not None:
                    r = test_connection_function()
                    if r is True:
                        self.logger.info("Service is ready")
                        service_ready = True
                    else:
                        attempts -= 1
                        self.logger.info(
                            "Service is not ready yet. Attempts remaining:" + str(
                                attempts))
                        if attempts > 0:
                            time.sleep(sleep_time)
                else:
                    self.logger.info("Empty test_connection_function provided")
                    self.logger.info("Service is ready")
                    service_ready = True
        return None

    def is_container_running(self, container_name: str) -> bool:
        running_status = False
        client = docker.from_env()
        try:
            container = client.containers.get(container_name)
            self.logger.info(f"Container status: {container.status}")

            if container.status == "running":
                running_status = True
        except (NotFound, APIError) as e:
            self.logger.error(
                f"Exception in attempt to check status container: {str(e)}")
        finally:
            client.close()
        return running_status

    def stop_container(self, container_name: str):
        self.logger.info(
            "Searching for container with the name: " + container_name)

        client = docker.from_env()

        try:
            container = client.containers.get(container_name)
            self.logger.info(f"Container status: {container.status}")

            if container.status == "running":
                self.logger.info("Container is running. Issuing stop request.")
                container.kill()

                self.logger.info(client.containers.get(container_name).status)
            assert client.containers.get(container_name).status != "running"

        except (NotFound, APIError) as x:
            self.logger.error(
                f"Exception in attempt to stop container: {str(x)}")

        finally:
            client.close()

    def start_container(self, container_name: str, directory: str,
        sleep_time: int = 1, max_retry_attempts: int = 3, log_filename="logs",
        test_connection_function=None):

        if self.is_container_running(container_name):
            self.logger.info(
                f"Container: '{container_name}' is running, skipping container kill step ...")
            return None

        self._ready_container(directory, sleep_time, max_retry_attempts,
                              log_filename, test_connection_function)
        return None
