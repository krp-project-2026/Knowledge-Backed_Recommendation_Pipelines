import logging
import os
import time
from typing import Any, Dict, List
from influxdb_client import InfluxDBClient

from modules.artifacts import AbstractArtifact

logging.basicConfig(
	level=logging.INFO,
	handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
	format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
	datefmt='%Y-%m-%d %H:%M:%S'
)


class IncubatorInfluxDBConnector(AbstractArtifact):

	def __init__(self, cfgs: Dict[str, Any] | None = None):
		self.logger = logging.getLogger("IncubatorInfluxDBConnector")
		super().__init__(self.logger)

		cfgs = cfgs or {}
		# Prefer explicit configs, then environment variables, then defaults
		self.url = cfgs.get("url") or os.getenv("INFLUX_URL", "http://localhost:8086")
		self.token = cfgs.get("token") or os.getenv("INFLUX_TOKEN", "")
		self.org = cfgs.get("org") or os.getenv("INFLUX_ORG", "")
		self.bucket = cfgs.get("bucket") or os.getenv("INFLUX_BUCKET", "")

		# Try to import the official client
		self._client = None
		try:
			self._client = InfluxDBClient(url=self.url, token=self.token, org=self.org)
			self._query_api = self._client.query_api()
			self.logger.info("InfluxDB client initialized.")
		except Exception as e:  # pragma: no cover - environment dependent
			self.logger.warning(
				"Failed to import influxdb_client. Please install influxdb-client to use InfluxDB connector."
			)
			self.logger.debug(f"influx import error: {e}")
			self._client = None

	def _build_simple_flux(self, measurement: str, start: str = "-5m", stop: str = None, limit: int = 100) -> str:
		# Build a minimal Flux query selecting fields for the measurement
		# Keep it generic: pivot field values into columns
		time_range = f"range(start: {start})"
		if stop:
			time_range = f"range(start: {start}, stop: {stop})"

		flux = (
			f'from(bucket: "{self.bucket}") |> {time_range} '
			f'|> filter(fn: (r) => r._measurement == "{measurement}") '
			f'|> limit(n: {int(limit)}) '
			f'|> pivot(rowKey:["_time"], columnKey:["_field"], valueColumn:"_value")'
		)
		return flux

	@staticmethod
	def _parse_query_result(tables) -> List[Dict[str, Any]]:
		# tables is an iterable of FluxTable (from influxdb-client)
		out = []
		for table in tables:
			for record in table.records:
				row = dict(record.values)
				# simplify field names if necessary
				out.append(row)
		return out

	def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
		t0 = time.perf_counter()
		self.logger.info("Running IncubatorInfluxDBConnector")
		self.logger.debug(f"Received payload: {payload}")

		if self._client is None:
			err = (
				"influxdb-client not available. Install via `pip install influxdb-client` "
				"or provide a suitable `cfgs` using an alternative connector."
			)
			self.logger.error(err)
			raise RuntimeError(err)

		# If a raw query is provided, execute it, otherwise construct a simple one
		query = payload.get("query")
		if not query:
			measurement = payload.get("measurement") or payload.get("measurement_name") or payload.get("measurement")
			if not measurement:
				raise ValueError("Either 'query' or 'measurement' must be provided in payload")
			start = payload.get("start", "-5m")
			stop = payload.get("stop")
			limit = int(payload.get("limit", 100))
			query = self._build_simple_flux(measurement, start=start, stop=stop, limit=limit)

		try:
			tables = self._query_api.query(query, org=self.org)
			results = self._parse_query_result(tables)
		except Exception as e:
			self.logger.error(f"InfluxDB query failed: {e}")
			return {"error": str(e), "latency_ms": (time.perf_counter() - t0) * 1000.0}

		return {
			"results": results,
			"latency_ms": (time.perf_counter() - t0) * 1000.0
		}
