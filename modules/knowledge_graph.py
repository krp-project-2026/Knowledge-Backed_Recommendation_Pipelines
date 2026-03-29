import logging
import platform
import subprocess
import time
import traceback

from SPARQLWrapper import SPARQLWrapper, JSON, POST

QUERY_SERVER_URL = "http://localhost:3030/krp/sparql"
UPDATE_SERVER_URL = "http://localhost:3030/krp/update"

logging.basicConfig(
    level=logging.INFO,
    handlers=[logging.FileHandler("logs"), logging.StreamHandler()],
    format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

KG_CMD = {
    "windows": {
        "start": "gradlew.bat startFuseki",
        "load": "gradlew.bat owlLoad",
        "stop": "gradlew.bat stopFuseki"
    },
    "linux": {
        "start": "./gradlew startFuseki",
        "load": "./gradlew owlLoad",
        "stop": "./gradlew stopFuseki",
    }
}


def remove_uri_prefix(node: str) -> str:
    return node.split("#")[-1] if node else ""

class KnowledgeGraphService:

    def __init__(self):
        self.logger = logging.getLogger("KnowledgeGraphService")
        self._os_type = 'windows' if platform.system().lower() == 'windows' else 'linux'
        self._start_cmd = KG_CMD[self._os_type]['start']
        self._load_cmd = KG_CMD[self._os_type]['load']
        self._stop_cmd = KG_CMD[self._os_type]['stop']

    def start(self, directory: str, sleep_time: int = 2,
              max_attempts: int = 3,
              log_filename: str = "logs"):
        self.logger.info("Starting Knowledge Graph service ...")

        fuseki_up, data_loaded = self._knowledge_graph_status()

        if fuseki_up and data_loaded:
            self.logger.info("Knowledge Graph is already running with data loaded. Skipping start.")
            return None

        if fuseki_up and not data_loaded:
            self.logger.info("Knowledge Graph is running but contains no data. Will reload ontology.")

        with open(log_filename, 'wt') as f:
            if not fuseki_up:
                self.logger.info("Fuseki not running. Starting Fuseki server ...")
                proc = subprocess.run(self._start_cmd, cwd=directory,
                                      shell=True, stdout=f)
                if proc.returncode == 0:
                    self.logger.info("Fuseki server started successfully.")
                else:
                    self.logger.error(
                        f"Fuseki server failed to start: {str(proc.stderr)}")

            self.logger.info("Loading ontology data into Knowledge Graph ...")
            proc = subprocess.run(self._load_cmd, cwd=directory,
                                  shell=True, stdout=f)
            if proc.returncode == 0:
                self.logger.info("Ontology data loaded successfully.")
            else:
                self.logger.error(
                    f"Ontology data failed to load: {str(proc.stderr)}")

            is_service_ready = False
            attempts = max_attempts
            while not is_service_ready and attempts > 0:
                _, is_service_ready = self._knowledge_graph_status()
                if is_service_ready:
                    self.logger.info("Service is ready")
                else:
                    attempts -= 1
                    self.logger.info(
                        "Service is not ready yet. Attempts remaining:" + str(attempts))
                    if attempts > 0:
                        time.sleep(sleep_time)
            return None

    def stop(self, directory: str, log_filename: str = "logs"):
        self.logger.info("Stopping Knowledge Graph service ...")

        with open(log_filename, 'wt') as f:
            proc = subprocess.run(self._stop_cmd, cwd=directory,
                                  shell=True, stdout=f)

            if proc.returncode == 0:
                self.logger.info(
                    "Knowledge Graph service stopped successfully.")
            else:
                self.logger.error(
                    f"Knowledge Graph service failed to stop: {str(proc.stderr)}")
            return None

    def _knowledge_graph_status(self) -> tuple[bool, bool]:
        """Returns (fuseki_up, data_loaded)."""
        try:
            client = KnowledgeGraphClient()
            res = client.query("SELECT * WHERE { ?sub ?pred ?obj . } LIMIT 10")
            return True, res is not None and len(res) > 1
        except Exception as e:
            self.logger.debug(f"{str(e)}")

        self.logger.info(
            "Unable to connect to Knowledge Graph service, will proceed to start the service!")
        return False, False


class KnowledgeGraphClient:

    def __init__(self, query_server_url=QUERY_SERVER_URL,
        update_server_url=UPDATE_SERVER_URL):
        assert query_server_url, "Query server URL must be provided"
        assert update_server_url, "Update server URL must be provided"

        self._query_server = SPARQLWrapper(query_server_url)
        self._update_server = SPARQLWrapper(update_server_url)
        self._query_server.setReturnFormat(JSON)
        self._update_server.setReturnFormat(JSON)
        self._logger = logging.getLogger("KnowledgeLayerClient")

    def query(self, query: str):
        self._logger.debug("Executing SPARQL query")
        self._logger.debug(query)
        try:
            self._query_server.setQuery(query)
            res = self._query_server.queryAndConvert()
            self._logger.debug(f"SPARQL query result: {res}")
            return self._process_response(res)

        except Exception as e:
            # traceback.print_tb(e.__traceback__)
            self._logger.error(f"Error executing SPARQL query: {str(e)}")
            raise e

    def update(self, query: str):
        self._logger.debug("Executing SPARQL update ")
        self._logger.debug(query)
        try:
            self._update_server.setMethod(POST)
            self._update_server.setQuery(query)
            self._update_server.query()

        except Exception as e:
            # traceback.print_tb(e.__traceback__)
            self._logger.error(f"Error executing SPARQL update: {str(e)}")
            raise e

    def _process_response(self, res: dict) -> list | dict:
        data = []
        if 'results' in res.keys() and res['results']:
            keys = set(res['head']['vars'])
            for binding in res['results']['bindings']:
                data.append(self._process_binding(binding, keys))
        return data

    @staticmethod
    def _process_binding(binding: dict, keys: set) -> dict:
        _binding = {}
        for k in keys:
            if k in binding.keys():
                _type = str(binding[k]['type'])
                _binding[k] = str(binding[k][
                                      'value']) if _type.lower() == "literal" else remove_uri_prefix(
                    str(binding[k]['value']))
            else:
                _binding[k] = ""
        return _binding
