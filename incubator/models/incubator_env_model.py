from __future__ import annotations

import logging
import math
import random
import time
from dataclasses import dataclass
from typing import Dict, Any, Optional

from modules.artifacts import AbstractArtifact


@dataclass
class EnvState:
    time_ms: float = 0.0
    t1: float = 22.0
    t2: float = 22.0
    t3: float = 22.0
    heater: float = 0.0
    fan: float = 0.0


@dataclass
class EnvParams:
    # Thermal dynamics
    tau_t: float = 220.0  # thermal time constant (s)
    heater_gain: float = 18.0  # °C above ambient at heater=1 (steady)
    fan_cooling_gain: float = 3.0  # °C cooling effect at fan=1
    # Noise
    noise_t: float = 0.03


class IncubatorEnvModel(AbstractArtifact):

    def __init__(self, state: Optional[EnvState] = None,
        params: Optional[EnvParams] = None):

        self.logger = logging.getLogger("IncubatorEnvModel")
        super().__init__(self.logger)
        self.state = state or EnvState()
        self.params = params or EnvParams()
        self._last_ts: Optional[float] = 0.0

    def step(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        t0 = time.perf_counter()

        ts = float(payload.get("time", time.time()))
        t1 = float(payload.get("t1", 22.0))
        t2 = float(payload.get("t2", 22.0))
        t3 = float(payload.get("t3", 22.0))
        avg_t = (t1 + t2 + t3) / 3
        fan_on = bool(payload.get("fan_on", False))
        heater_on = bool(payload.get("heater_on", False))
        self.state.heater = 1.0 if heater_on is True else 0.0
        self.state.fan = 1.0 if fan_on is True else 0.0

        if self._last_ts is None:
            dt = 1.0
        else:
            dt = max(0.05, min(10.0, ts - self._last_ts))  # clamp for stability
        self._last_ts = ts

        # Thermal target: ambient + heater effect - fan cooling
        t_target = (
            avg_t
            + self.params.heater_gain * self.state.heater
            - self.params.fan_cooling_gain * self.state.fan
        )

        # First-order approach to target
        alpha_t = 1.0 - math.exp(-dt / self.params.tau_t)
        self.state.t1 += alpha_t * (t_target - self.state.t1) + random.gauss(
            0.0, self.params.noise_t)
        self.state.t2 += alpha_t * (t_target - self.state.t2) + random.gauss(
            0.0, self.params.noise_t)
        self.state.t3 += alpha_t * (t_target - self.state.t3) + random.gauss(
            0.0, self.params.noise_t)

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "t1": self.state.t1,
            "t2": self.state.t2,
            "t3": self.state.t3,
            "dt": dt,
            "latency_ms": latency_ms
        }

    def run(self, payload: Dict[str, Any], horizon_steps: int = 1) -> Dict[
        str, Any]:
        """
        Convenience method used by predictive/workflow artifacts: roll forward N steps.
        """
        snap_state = EnvState(**self.state.__dict__)
        outs = []
        for _ in range(max(1, int(horizon_steps))):
            outs.append(self.step(payload))

        # restore (pure prediction)
        self.state = snap_state
        return {
            "horizon_steps": horizon_steps,
            "pred": outs
        }
