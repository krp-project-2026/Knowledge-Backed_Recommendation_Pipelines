from __future__ import annotations

import json
import logging
from typing import Callable, Optional, Dict, Any

import paho.mqtt.client as mqtt

from modules.artifacts import AbstractArtifact

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class IncubatorMQTTConnector(AbstractArtifact):

    def __init__(self, broker_host: str = "localhost", broker_port: int = 1883, topic: str = "incubator/telemetry"):
        super().__init__(logging.getLogger("IncubatorMQTTConnector"))
        self.broker_host = broker_host
        self.broker_port = int(broker_port)
        self.topic = topic
        self._cb: Optional[Callable[[Dict[str, Any]], None]] = None
        self._client = None

    def on_message(self, cb: Callable[[Dict[str, Any]], None]) -> None:
        self._cb = cb

    def connect(self) -> None:
        self._client = mqtt.Client()
        self._client.on_message = self._on_message
        self._client.connect(self.broker_host, self.broker_port, keepalive=30)
        self._client.subscribe(self.topic)
        self._client.loop_start()

    def _on_message(self, client, userdata, msg) -> None:  # pragma: no cover
        if not self._cb:
            return
        payload = msg.payload.decode("utf-8")
        try:
            data = json.loads(payload)
        except Exception:
            data = {"raw": payload}
        self._cb(data)

    # Harness-friendly local injection
    def emit_local(self, data: Dict[str, Any]) -> None:
        if self._cb:
            self._cb(data)

    def close(self) -> None:
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
            self._client = None

    def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self.logger.info("Running IncubatorMQTTConnector")
        self.logger.debug(f"Received payload: {payload}")
        self.emit_local(payload)
        return {"status": "emitted"}
