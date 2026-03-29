import logging
import math
import time
from dataclasses import dataclass

import joblib

from modules.artifacts import AbstractArtifact


@dataclass
class RunningStats:
    n: int = 0
    mean: float = 0.0
    m2: float = 0.0

    def update(self, x: float) -> None:
        self.n += 1
        delta = x - self.mean
        self.mean += delta / self.n
        delta2 = x - self.mean
        self.m2 += delta * delta2

    @property
    def var(self) -> float:
        if self.n < 2:
            return 0.0
        return self.m2 / (self.n - 1)

    @property
    def std(self) -> float:
        return math.sqrt(max(1e-9, self.var))

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

class IncubatorAnomalyDetector(AbstractArtifact):

    def __init__(self, model_path: str = None, z_threshold: float = 3.0,
        warmup: int = 30):
        super().__init__(logging.getLogger("IncubatorAnomalyDetector"))
        self.z_threshold = float(z_threshold)
        self.warmup = int(warmup)
        self.stats_t = RunningStats()

        try:
            self.model = joblib.load(model_path)
            self.logger.info(
                f"Loaded anomaly detection model from {model_path}")
        except Exception as e:
            self.logger.error(f"Failed to load model from {model_path}: {e}")
            self.model = None

    def _score_fallback(self, t1: float, t2: float, t3: float) -> float:
        # robust-ish combined z score
        if self.stats_t.n < 2:
            return 0.0
        mean = self.stats_t.mean
        std = self.stats_t.std
        z1 = abs((t1 - mean) / std)
        z2 = abs((t2 - mean) / std)
        z3 = abs((t3 - mean) / std)
        return (z1 + z2 + z3) / 3.0

    def _infer_model(self, t1: float, t2: float, t3: float) -> float:
        x = [[t1, t2, t3]]
        # best-effort compatibility
        if hasattr(self.model, "decision_function"):
            v = self.model.decision_function(x)
            return float(v[0]) if hasattr(v, "__len__") else float(v)

        if hasattr(self.model, "predict_proba"):
            p = self.model.predict_proba(x)
            # assume anomaly is class 1
            return float(p[0][1])
        if hasattr(self.model, "predict"):
            y = self.model.predict(x)
            return float(y[0])

        return 0.0

    def run(self, payload: dict) -> dict:
        t0 = time.perf_counter()

        t1 = float(payload.get("t1", 0))
        t2 = float(payload.get("t2", 0))
        t3 = float(payload.get("t3", 0))

        # update running stats first (streaming)
        self.stats_t.update(t1)
        self.stats_t.update(t2)
        self.stats_t.update(t3)

        if self.model is not None:
            # expected: model exposes predict_proba or decision_function
            score = self._infer_model(t1, t2, t3)
        else:
            score = self._score_fallback(t1, t2, t3)

        is_ready = (self.stats_t.n >= self.warmup)
        is_anomaly = bool(is_ready and score >= self.z_threshold)

        return {
            "anomaly": is_anomaly,
            "score": float(score),
            "latency": (time.perf_counter() - t0) * 1000.0,
            "details": {
                "warmup_ok": is_ready,
                "n": self.stats_t.n,
                "mean_t": self.stats_t.mean,
                "std_t": self.stats_t.std
            },
        }