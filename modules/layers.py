import datetime
import itertools
import json
import re
import shutil
import time
from enum import Enum
from pathlib import Path
from typing import Iterable, Any

import numpy as np
import yaml
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

import modules.utils as utils
from modules.artifacts import AbstractArtifact
from modules.docker import DockerService
from modules.knowledge_graph import KnowledgeGraphClient
from modules.rabbitmq import RabbitMQProducer

SYS_NAMESPACE = "http://lab.com/krp/sys"
DT_NAMESPACE = "http://lab.com/krp/dt"

def format_folder_name(name: str) -> str:
    """
    Convert CamelCase (or mixedCase) to snake_case.
    """
    name = re.sub(r'(.)([A-Z][a-z]+)', r'\1_\2', name)
    name = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', name)
    return name.replace('-', '_').replace(' ', '_').lower()

class ModelType(Enum):
    FMU = "fmu"
    ML = "ml"
    PHYSICS = "physics"
    CONTAINER = "container"
    CONNECTOR = "connector"
    WORKFLOW = "workflow"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def parse(cls, s: str) -> 'ModelType':
        for m in cls:
            if m.value.lower() == s.lower():
                return m
        raise ValueError(f"'{s}' is not a valid ModelType value")

    @classmethod
    def is_model(cls, s: str):
        return s.lower() in ["ml", "physics", 'workflow']

class PreferredPrecision(Enum):
    LOW = "LowPrecision"
    MEDIUM = "MediumPrecision"
    HIGH = "HighPrecision"

    def __str__(self) -> str:
        return self.name.lower()

    @classmethod
    def parse(cls, s: str):
        for p in cls:
            if p.name.lower() == s.lower():
                return p.value
        raise ValueError(f"'{s}' is not a valid Precision value")


class PreferredFidelity(Enum):
    LOW = "LowFidelity"
    MEDIUM = "MediumFidelity"
    HIGH = "HighFidelity"

    def __str__(self) -> str:
        return self.name.lower()

    @classmethod
    def parse(cls, s: str):
        for p in cls:
            if p.name.lower() == s.lower():
                return p.value
        raise ValueError(f"'{s}' is not a valid Precision value")

class PreferredLatency(Enum):
    SOFT_REAL_TIME = "SoftRealTimeLatency"
    HARD_REAL_TIME = "HardRealTimeLatency"
    BATCH = "BatchLatency"

    def __str__(self) -> str:
        return self.name.lower()

    @classmethod
    def parse(cls, s: str):
        for l in cls:
            if l.name.lower() == s.lower():
                return l.value
        raise ValueError(f"'{s}' is not a valid Latency value")


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ARTIFACT_CORPUS_IS_REQUIRED = "Artifact corpus path must be provided"

# Knowledge Layer
class KnowledgeLayer:

    def __init__(self, sys_namespace: str = SYS_NAMESPACE, dt_namespace: str = DT_NAMESPACE):
        """
        Initialize KnowledgeLayer with ontology
        :param sys_namespace:
        :param dt_namespace:
        """
        assert sys_namespace, "System namespace must be provided"
        assert dt_namespace, "DT namespace must be provided"
        self._sys_namespace = sys_namespace
        self._dt_namespace = dt_namespace
        self._logger = utils.get_logger("KnowledgeLayer")
        self._kg_client = KnowledgeGraphClient()

    def generate_semantic_profile(self, service_specification: dict, profile_output_path: str) -> dict:
        """
        Build service semantic profile for a given service
        :param service_specification:
        :param profile_output_path:
        :return: ServiceSemanticProfile JSON
        """
        assert service_specification, "Service specification must be provided"
        assert "service_name" in service_specification, "Service name must be provided in service request"

        service, service_desc = self._find_service(service_specification['service_name'])
        assert service, f"Service '{service_specification["service_name"]}' not found in ontology"

        # Expand service semantics
        service_qualities = self._infer_qualities(service)
        service_schemas = self._infer_required_schemas(service)
        available_candidates = self._infer_candidate_components(service, [])
        filtered_candidates = self._infer_candidate_components(service, service_qualities)

        # Convert to dict for easier consumption
        profile = {
            "id": service,
            "description": service_desc,
            "inferred_schemas": service_schemas,
            "inferred_qualities": service_qualities,
            "required_qualities": self._extract_required_qualities(service_specification.get("qualities", {})),
            "available_candidates": available_candidates,
            "filtered_candidates": filtered_candidates,
            "required_fields": service_specification.get("fields", {}),
        }

        utils.save_as_json(profile_output_path, profile)

        return profile

    @staticmethod
    def _extract_required_qualities(qualities: dict) -> list:
        required_qualities = []
        if "precision" in qualities and qualities["precision"]:
            required_qualities.append(PreferredPrecision.parse(qualities["precision"]))
        if "fidelity" in qualities and qualities["fidelity"]:
            required_qualities.append(PreferredFidelity.parse(qualities["fidelity"]))
        if "latency" in qualities and qualities["latency"]:
            required_qualities.append(PreferredLatency.parse(qualities["latency"]))
        if "safety_compliant" in qualities and qualities["safety_compliant"]:
            required_qualities.append('SafetyCompliant')

        return required_qualities

    def _find_service(self, label: str, max_results: int = 1) -> tuple[str, str]:
        q = f"""
            PREFIX sys: <{self._sys_namespace}#>
            SELECT ?service ?label ?description
            WHERE {{
                ?service a sys:Service ;
                sys:label ?label .
                OPTIONAL {{ ?service sys:desc ?description }}
                FILTER (LCASE(STR(?label)) = LCASE("{label}"))
            }} 
            LIMIT {max_results}
        """
        res = None, None
        for row in self._kg_client.query(q):
            res = row['service'], row['description']
        return res

    def _infer_required_fields(self, schemas:list) -> list[str]:
        if len(schemas) == 0:
            return []
        res = set()
        for schema in schemas:
            q = f"""
                PREFIX sys: <{self._sys_namespace}#>
                PREFIX dt: <{self._dt_namespace}#>
                SELECT ?field ?field_name 
                WHERE {{ 
                    dt:{schema} a sys:Schema;
                    sys:hasField ?field .
                    ?field sys:field_name ?field_name .
                }}
            """
            for row in self._kg_client.query(q):
                res.add(row['field_name'])
        return list(res)

    def _infer_required_schemas(self, service_uri:str) -> dict:
        q = f"""
            PREFIX sys: <{self._sys_namespace}#>
            PREFIX dt: <{self._dt_namespace}#>
            SELECT ?schema 
            WHERE {{ dt:{service_uri} sys:hasSchema ?schema . }}
        """
        res = {}
        for row in self._kg_client.query(q):
            res[row['schema']] = self._infer_required_fields([row['schema']])
        return res

    def _infer_candidate_components(self, service: str, qualities: list) -> list[str]:
        filters, constraints_arr = [], []
        for qa in qualities:
            constraints_arr.append(f"dt:{qa}")

        if constraints_arr:
            filters.append(f""" sys:hasQuality ?qa . FILTER (?qa IN ({", ".join(constraints_arr)} )) """)
        q = f"""
            PREFIX sys: <{self._sys_namespace}#>
            PREFIX dt: <{self._dt_namespace}#>
            SELECT DISTINCT ?artifact 
            WHERE {{ ?artifact a sys:Artifact ; sys:suitableFor dt:{service} ;
              {"\n".join(filters)}
            }}
        """
        res = []
        for row in self._kg_client.query(q):
            res.append(row['artifact'])
        return res

    def _infer_qualities(self, service: str) -> list[str]:
        q = f"""
            PREFIX sys: <{self._sys_namespace}#>
            PREFIX dt: <{self._dt_namespace}#>
            SELECT ?quality
            WHERE {{ dt:{service} sys:hasQuality ?quality . }}
        """
        res = []
        for row in self._kg_client.query(q):
            res.append(row['quality'])
        return res

# Metric Layer
class MetricLayer:

    def __init__(self, artifact_corpus_path: str, metric_rules: str = "modules/configs/metric_mapping_rules.json"):
        """
        Initialize MetricLayer with ontology rules and artifact corpus
        :param metric_rules:
        :param artifact_corpus_path:
        """
        assert metric_rules, "Rule profile path must be provided"
        assert artifact_corpus_path, ARTIFACT_CORPUS_IS_REQUIRED
        self._logger = utils.get_logger("MetricLayer")
        self._artifact_corpus = utils.load_file_as_json(artifact_corpus_path)
        self._ontology_rules = utils.load_file_as_json(metric_rules)

    def generate_metrics(self, semantic_profile_path: str, profile_output_path:str) -> dict:
        """
        Generate metric profile based on service semantic profile and ontology rules
        :param semantic_profile_path:
        :param profile_output_path:
        :return: metric_profile JSON
        """
        assert semantic_profile_path, "Semantic profile path must be provided"
        semantic_profile = utils.load_file_as_json(semantic_profile_path)

        qualities = semantic_profile["required_qualities"] if "required_qualities" in semantic_profile else \
        semantic_profile["inferred_qualities"]

        metrics, tradeoffs = {}, []
        for qa in qualities:
            if qa not in self._ontology_rules:
                continue
            rules = self._ontology_rules[qa]
            tradeoffs.extend(rules.get("tradeoffs", []))
            for metric, spec in rules.get("metrics", {}).items():
                metrics[metric] = {
                    "target": spec["target"],
                    "tolerance": spec["tolerance"],
                    "source": "ontology_rule"
                }

        # Learned adjustments from artifact metadata
        learned_metrics = self._learn_from_artifacts(semantic_profile)
        metrics.update(learned_metrics)

        # Enumerate trade-offs
        tradeoffs = self._enumerate_tradeoffs(metrics)  # TODO:: Perhaps integrate with LLMs for more complex reasoning
        profile = {
            "service_id": semantic_profile["id"],
            "service_description": semantic_profile['description'] if 'description' in semantic_profile else "",
            "metric_targets": metrics,
            "tradeoffs": tradeoffs,
        }
        utils.save_as_json(profile_output_path, profile)
        return profile

    def _learn_from_artifacts(self, service_semantic_profile: dict) -> dict:
        """
        Learn metric adjustments from artifact metadata
        :param service_semantic_profile:
        :return: Learned metrics
        """
        relevant = []
        for artifact in self._artifact_corpus:
            if service_semantic_profile["id"] in artifact.get("suitable_for", []):
                relevant.append(artifact)
        if not relevant:
            return {}
        latency_vals, precision_vals = [], []
        for a in relevant:
            m = a.get("metrics", {})
            if "latency" in m:
                latency_vals.append(m["latency"])
            if "precision" in m:
                precision_vals.append(m["precision"])
        learned = {}
        if len(latency_vals) > 0:
            learned["latency"] = {
                "target": round(float(np.median(latency_vals)), 3),
                "tolerance": (min(latency_vals), max(latency_vals)),
                "source": "learned_metadata"
            }
        if len(precision_vals) > 0:
            learned["precision"] = {
                "target": round(float(np.median(precision_vals)), 3),
                "tolerance": (min(precision_vals), max(precision_vals)),
                "source": "learned_metadata"
            }
        return learned

    @staticmethod
    def _enumerate_tradeoffs(metrics: dict) -> list[dict]:
        """
        Identify potential trade-offs between metrics
        :param metrics:
        :return: trade-offs list
        """
        # Arbitrary example
        tradeoffs = []
        if "precision" in metrics and "latency" in metrics:
            tradeoffs.append({
                "tradeoff": "precision_vs_latency",
                "rule": "precision may drop by +/- 0.5 if latency increases more than 2s",
                "type": "soft_constraint"
            })
        return tradeoffs

# Recommendation Layer
class RecommendationLayer:
    DEFAULT_WEIGHTS: dict[str, float] = {
        "fidelity": 0.3,
        "schema": 0.3,
        "latency": 0.3,
        "embedding": 0.1,
    }

    def __init__(self, artifact_corpus_path: str, metric_rules: str = 'modules/configs/metric_mapping_rules.json',
                 weights: dict[str, float] = None, normalize_weights: bool = True):
        """
        Initialize RecommendationLayer with artifact corpus and ontology
        :param artifact_corpus_path:
        :param metric_rules:
        :param weights:
        """
        assert artifact_corpus_path, ARTIFACT_CORPUS_IS_REQUIRED

        self._logger = utils.get_logger("RecommendationLayer")
        self._artifact_corpus_path = artifact_corpus_path
        self._artifacts = utils.load_file_as_json(self._artifact_corpus_path)
        self._ontology_rules = utils.load_file_as_json(metric_rules)
        self._normalize_weights = normalize_weights
        self._weights = self._prepare_weights(weights or self.DEFAULT_WEIGHTS)
        self._fidelity_scores = { "low": 0.5, "medium": 0.75, "high": 1}
        self._build_embedding_index()
        self._kg_client = KnowledgeGraphClient()
        self._schema_fields_cache: dict[str, list[str]] = {}

    def _prepare_weights(self, weights: dict[str, float]) -> dict[str, float]:
        merged = dict(self.DEFAULT_WEIGHTS)
        merged.update(weights or {})

        missing = set(self.DEFAULT_WEIGHTS) - set(merged)
        if missing:
            raise ValueError(f"Missing weights for features: {sorted(missing)}")

        invalid = [k for k, v in merged.items() if v < 0]
        if invalid:
            raise ValueError(f"Weights must be non-negative. Invalid keys: {invalid}")

        if self._normalize_weights:
            total = sum(merged.values())
            if total <= 0:
                raise ValueError("Sum of weights must be > 0")
            merged = {k: v / total for k, v in merged.items()}

        return merged

    def set_weights(self, weights: dict[str, float]) -> None:
        """Update active weights for subsequent recommendation runs."""
        self._weights = self._prepare_weights(weights)

    def get_weights(self) -> dict[str, float]:
        return dict(self._weights)

    def evaluate_weight_grid(
            self,
            semantic_profile_path: str,
            metric_profile_path: str,
            weight_grid: Iterable[dict[str, float]],
            output_csv_path: str,
            top_k: int = 5,
    ) -> list[dict[str, Any]]:

        rows: list[dict[str, Any]] = []
        for trial_idx, raw_weights in enumerate(weight_grid, start=1):
            normalized_weights = self._prepare_weights(raw_weights)
            recommendations = self.generate_recommendations(
                semantic_profile_path=semantic_profile_path,
                metric_profile_path=metric_profile_path,
                is_ablation_experiment=True,
                no_components=top_k,
                weights_override=normalized_weights
            )

            row: dict[str, Any] = {
                "Trial": trial_idx,
                "Weights_json": json.dumps(normalized_weights, sort_keys=True),
                "Top_1_artifact": recommendations[0]["artifact_id"] if recommendations else "",
                "Top_1_score": recommendations[0]["score"] if recommendations else "",
                "CSR_at_1": recommendations[0]["constraints_satisfied"]
            }
            if top_k >= 3:
                csr = False
                for rank in range(0, 4):
                    if recommendations[rank]["constraints_satisfied"]:
                        csr = True
                        break
                row["CSR_at_3"] = csr

            if top_k >= 5:
                if row["CSR_at_3"]:
                    row["CSR_at_5"] = True
                else:
                    csr = False
                    for rank in range(0, 6):
                        if recommendations[rank]["constraints_satisfied"]:
                            csr = True
                            break
                    row["CSR_at_5"] = csr

            for feature_name, weight_value in normalized_weights.items():
                row[f"w_{feature_name}"] = round(weight_value, 6)

            for rank in range(1, top_k + 1):
                row[f"Top_{rank}_Artifact"] = recommendations[rank - 1]["artifact_id"] if len(
                    recommendations) >= rank else ""
                row[f"Top_{rank}_Score"] = recommendations[rank - 1]["score"] if len(recommendations) >= rank else ""
            rows.append(row)

        utils.save_as_csv(output_csv_path, rows)
        return rows

    @classmethod
    def build_small_weight_grid( cls, search_values: dict[str, list[float]] = None, constrain_to_sum_1: bool = True, tolerance: float = 1e-9) -> list[dict[str, float]]:

        keys = list(cls.DEFAULT_WEIGHTS.keys())
        combos = itertools.product(*(search_values[k] for k in keys))
        grid: list[dict[str, float]] = []
        for combo in combos:
            candidate = dict(zip(keys, combo))
            if not constrain_to_sum_1 or abs(sum(candidate.values()) - 1.0) <= tolerance:
                grid.append(candidate)
        return grid

    def generate_recommendations(
            self,
            semantic_profile_path: str,
            metric_profile_path: str,
            profile_output_path: str = None,
            no_components: int = 5,
            weights_override: dict[str, float] = None,
            is_ablation_experiment=False,
            semantic_profile: dict = None,
            metric_profile: dict = None,
    ) -> dict | list[dict]:
        """
        Recommend artifacts based on service profile and metric profile
        :param weights_override:
        :param semantic_profile_path:
        :param metric_profile_path:
        :param profile_output_path:
        :param no_components:
        :param is_ablation_experiment: Used to calibrate the weights
        :param semantic_profile: Pre-loaded semantic profile dict (avoids disk read)
        :param metric_profile: Pre-loaded metric profile dict (avoids disk read)
        :return: list of recommended artifacts
        """
        semantic_profile = semantic_profile or utils.load_file_as_json(semantic_profile_path)
        metric_profile = metric_profile or utils.load_file_as_json(metric_profile_path)
        candidates = self._retrieve_candidates(semantic_profile)
        active_weights = self._prepare_weights(weights_override) if weights_override else self._weights
        ranked_candidates = []
        for idx, artifact in enumerate(candidates):
            features, constraints = self._compute_features(artifact, semantic_profile, metric_profile, idx)
            score = round(self._aggregate_score(features, active_weights), 2)
            ranked_candidates.append({
                "artifact_id": artifact["id"],
                "title": artifact["title"],
                "constraints_satisfied": self._is_constraint_satisfied(constraints),
                "score": score,
                "features": features,
                "rationale": self._build_rationale(features)
            })
        ranked_candidates.sort(key=lambda x: x["score"], reverse=True)

        if not is_ablation_experiment:
            json_artifact_list = {
                f"top-{no_components}": ranked_candidates[:no_components],
            }
            ranked_artifact_list = []

            # Fetch the highest ranking model
            fetched_highest_ranked_artifact = False
            for candidate in ranked_candidates:
                for a in self._artifacts:
                    if a['id'] == candidate['artifact_id']:
                        if ModelType.is_model(a['type']):
                            ranked_artifact_list.append(candidate)
                            fetched_highest_ranked_artifact = True
                            break
                if fetched_highest_ranked_artifact:
                    break

            has_fmu, has_connector = False, False
            for idx, artifact in enumerate(self._artifacts):
                features, constraints = self._compute_features(artifact, semantic_profile, metric_profile, idx)
                score = self._aggregate_score(features, active_weights)
                recommendation = {
                    "artifact_id": artifact["id"],
                    "title": artifact["title"],
                    "score": round(score, 3),
                    "constraints_satisfied": self._is_constraint_satisfied(constraints),
                    "features": features,
                    "rationale": self._build_rationale(features)
                }

                # Ensure that FMU is added to the list
                if artifact['type'].lower() == "fmu" and not has_fmu:
                    ranked_artifact_list.append(recommendation)
                    has_fmu = True

                # Ensure that a connector is added to the list
                if artifact['type'].lower() == "connector" and not has_connector:
                    ranked_artifact_list.append(recommendation)
                    has_connector = True

                if has_connector and has_fmu:
                    break

            # Sort new list
            ranked_artifact_list.sort(key=lambda x: x["score"], reverse=True)
            json_artifact_list["top-1"] = ranked_artifact_list

            utils.save_as_json(profile_output_path, json_artifact_list)

            return json_artifact_list

        else:  # Ablation Study
            ranked_artifact_list = ranked_candidates[:no_components]
            return ranked_artifact_list

    @staticmethod
    def _get_artifact_as_text(artifact: dict) -> str:
        desc = artifact.get("description", "")
        return f"{desc}"

    @staticmethod
    def _is_constraint_satisfied(constraints: dict) -> bool:
        is_satisfied = True
        for key in constraints.keys():
            if str(constraints[key]).lower() == 'no':
                is_satisfied = False
                break
        return is_satisfied

    def _build_embedding_index(self):
        self.texts = [self._get_artifact_as_text(a) for a in self._artifacts]
        self.vectorizer = TfidfVectorizer(stop_words="english")
        self.embeddings = self.vectorizer.fit_transform(self.texts)

    def _embedding_similarity(self, service_text: str, artifact_index: int) -> float:
        qv = self.vectorizer.transform([service_text])
        similarity_idx = cosine_similarity(qv, self.embeddings[artifact_index])[0][0]
        return round(max(0.0, float(similarity_idx)), 2)

    def _retrieve_candidates(self, service_profile: dict):
        service = service_profile.get("id", "")
        res = []
        for artifact in self._artifacts:
            if service in artifact["suitable_for"]:
                res.append(artifact)
        return res

    def _compute_features(self, artifact, semantic_profile: dict, metric_profile: dict, idx: int) -> tuple[dict, dict]:
        latency_score, is_latency_ok = self._latency_match(artifact["qualities"].get("latency"), metric_profile["metric_targets"].get("latency"))
        fidelity_score, is_fidelity_ok = self._fidelity_match(artifact["qualities"].get("fidelity"), metric_profile["metric_targets"].get("fidelity"))
        schema_score = self._schema_compatibility(artifact, semantic_profile)
        is_schema_ok = 'YES' if schema_score >= 0.8 else 'NO'

        features = {
            "fidelity": fidelity_score,
            "latency": latency_score,
            "schema": schema_score,
            "embedding": self._embedding_similarity(metric_profile.get("service_description", ""), idx)
        }

        constraints_satisfied = {
            "is_fidelity_ok": is_fidelity_ok,
            "is_latency_ok": is_latency_ok,
            "is_schema_ok": is_schema_ok,
        }

        return features, constraints_satisfied


    def _fidelity_match(self, artifact_fidelity, target) -> tuple[float, str]:
        score, is_constraint_ok = 0.5, 'N/A'
        if target:
            score = self._fidelity_scores.get(artifact_fidelity,0.5)
            is_constraint_ok = 'YES' if score >= target["target"] - target.get("tolerance", 0) else 'NO'
        return score, is_constraint_ok

    @staticmethod
    def _aggregate_score(features: dict[str, float], weights: dict[str, float]) -> float:
        return sum(weights.get(k, 0.0) * features[k] for k in features)

    def _latency_match(self, artifact_latency, target) -> tuple[float, str]:
        key = PreferredLatency.parse(artifact_latency) if artifact_latency else None
        numeric_latency,  numeric_target = None, None
        if key:
            numeric_latency = self._ontology_rules.get(key)
        if key and numeric_latency:
            numeric_target = float(numeric_latency['metrics']['latency']['target'])

        target_val = float(target['target']) if target is not None else float('inf')

        score, is_constraint_ok = 0.4, 'N/A'
        if numeric_target is not None:
            # avoid division by zero
            if target_val == 0:
                score =  1 if numeric_target == 0 else 0.0
            else:
                score = max(0.0, min(1, 1 - int(abs(target_val - numeric_target) / target_val)))
            is_constraint_ok = 'YES' if (numeric_target <= target_val) else 'NO'
        return score, is_constraint_ok

    def _schema_compatibility(self, artifact: dict, semantic_profile: dict):
        artifact_schemas = artifact.get("schemas", [])
        artifact_fields = self._infer_required_fields(artifact_schemas)
        required_schemas = list(semantic_profile.get('schemas', {}).keys())
        required_fields = semantic_profile.get('required_fields', [])

        if not required_schemas or not required_fields:
            return 0.8

        schema_overlap, fields_overlap = 1, 1
        if required_schemas and artifact_schemas:
            schema_overlap = len(set(s.lower() for s in artifact_schemas) & set(s.lower() for s in required_schemas))
            schema_overlap = schema_overlap / max(len(required_schemas), 1)

        if required_fields and artifact_fields:
            fields_overlap = len(set(f.lower() for f in artifact_fields) & set(f.lower() for f in required_fields))
            fields_overlap = fields_overlap / max(len(required_fields), 1)

        return (schema_overlap + fields_overlap) / 2.0

    def _infer_required_fields(self, schemas: list) -> list[str]:
        if len(schemas) == 0:
            return []
        res = set()
        for schema in schemas:
            if schema not in self._schema_fields_cache:
                q = f"""
                    PREFIX sys: <{SYS_NAMESPACE}#>
                    PREFIX dt: <{DT_NAMESPACE}#>
                    SELECT ?field ?field_name
                    WHERE {{
                        dt:{schema} a sys:Schema;
                        sys:hasField ?field .
                        ?field sys:field_name ?field_name .
                    }}
                """
                self._schema_fields_cache[schema] = [row['field_name'] for row in self._kg_client.query(q)]
            res.update(self._schema_fields_cache[schema])

        return list(res)

    @staticmethod
    def _build_rationale(features):
        reasons = []
        if features["fidelity"] >= 0.8:
            reasons.append("matches fidelity requirements")
        if features["latency"] >= 0.8:
            reasons.append("meets latency constraints")
        if features["schema"] < 0.5:
            reasons.append("may require schema adapter")
        return "; ".join(reasons)

# Scaffold Layer
class ScaffoldingLayer:

    def __init__(self, artifact_corpus_path:str):
        """
        Initialize ScaffoldingLayer with artifact corpus
        :param artifact_corpus_path:
        """
        assert artifact_corpus_path, ARTIFACT_CORPUS_IS_REQUIRED

        self._logger = utils.get_logger("ScaffoldingLayer")
        self._artifacts = utils.load_file_as_json(artifact_corpus_path)

    def health_check(self, container_name: str, experiment_directory: str, fmu: AbstractArtifact, retry_attempts: int = 3) -> bool:
        # Load service configurations
        configs = utils.load_config("modules/configs/services.conf")
        configs['rabbitmq']['ip'] = 'localhost'  # Update RabbitMQ IP for local testing

        recommendation_profile = utils.load_file_as_json(f"{experiment_directory}/profiles/recommendation_profile.json")
        rabbitmq_producer = RabbitMQProducer(configs['rabbitmq'])
        docker_srv = DockerService()

        recommended_artifacts = recommendation_profile.get("top-1", [])

        # Use the name of the selected artifact to get the correct queue name,
        # here use the first artifact (Assuming only one artifact is deployed)
        artifact_id = recommended_artifacts[0]['artifact_id']
        read_queue = configs[artifact_id]['rabbit_read_queue']
        write_queue = configs[artifact_id]['rabbit_write_queue']

        docker_srv.start_container(container_name=container_name, directory=experiment_directory, max_retry_attempts=retry_attempts)

        # Idle so the container can be fully started
        time.sleep(5)

        # Generate dummy telemetry data message using the data generator
        # This message needs to match the required fields of the selected service as not all services expect telemetry data as input
        # Here we use telemetry assuming the service is Predictive Analytics or Anomaly Detection
        message = fmu.run(payload=1)

        # Send test message to the service
        rabbitmq_producer.send_message(message=message, queue_name=read_queue)

        # Idle for 5s to complete processing
        time.sleep(5)

        # Fetch the processed message from the service output queue to verify the service is working as expected
        processed_msg = rabbitmq_producer.rabbitmq_client.get_message(write_queue)
        self._logger.info( f"Processed Message:\n{json.dumps(processed_msg, indent=2)}")
        return True

    def generate_scaffold(self, service_bundle: str, metric_profile_path: str,
        recommendation_profile_path: str,
        experiment_root_directory: str) -> str:
        """
        Generate scaffold for the service
        :param service_bundle:
        :param metric_profile_path:
        :param recommendation_profile_path:
        :param experiment_root_directory:
        :return:
        """
        assert service_bundle, "Service name bundle is required"

        # Resolve experiment root relative to project root
        bundle_path = PROJECT_ROOT / experiment_root_directory / "outputs" / service_bundle
        bundle_path.mkdir(parents=True, exist_ok=True)

        bundle_modules_path = bundle_path / "modules"
        bundle_modules_path.mkdir(parents=True, exist_ok=True)

        metrics = utils.load_file_as_json(metric_profile_path)
        recommendations = utils.load_file_as_json(recommendation_profile_path)
        if recommendations:
            recommendations = recommendations.get("top-1", [])

        selected_artifacts = []
        selected_artifacts_ids = [r['artifact_id'] for r in recommendations]

        for a in self._artifacts:
            if a["id"] in selected_artifacts_ids:
                selected_artifacts.append(a)

        self._logger.debug(f"Generating directory: {bundle_path}")

        try:
            # Copy module files
            shutil.copy2(PROJECT_ROOT / "modules/__init__.py", bundle_modules_path / "__init__.py")
            shutil.copy2(PROJECT_ROOT / "modules/configs/requirements.txt",
                         bundle_path / "requirements.txt")
            shutil.copy2(PROJECT_ROOT / "modules/rabbitmq.py", bundle_modules_path / "rabbitmq.py")
            shutil.copy2(PROJECT_ROOT / "modules/artifacts.py", bundle_modules_path / "artifacts.py")
            shutil.copy2(PROJECT_ROOT / "modules/utils.py", bundle_modules_path / "utils.py")

            for artifact in selected_artifacts:
                if artifact["type"].lower() in ['container', 'connector']:
                    continue
                else:
                    try:
                        self._copy_artifacts(str(bundle_path),
                                             experiment_root_directory,
                                             artifact)

                    except Exception as e:
                        self._logger.error(
                            f"Error: Failed to copy artifact files for artifact: {str(e)} ")

                    self._generate_container(bundle_path,
                                             experiment_root_directory,
                                             artifact)

            self._generate_manifest(bundle_path, selected_artifacts)
            self._generate_configs(bundle_path, metrics["metric_targets"])
            self._write_provenance(bundle_path, selected_artifacts_ids)

            return str(bundle_path)
        except Exception as e:
            shutil.rmtree(bundle_path)
            self._logger.error(f"Failed to generate scaffold: {e}")
            raise e

    def _copy_artifacts(self, bundle_directory:str, _root_dir:str, artifact:dict) -> None:
        """
        Copy artifact files to bundle directory
        :param bundle_directory:
        :param _root_dir:
        :param artifact:
        """
        try:
            bundle_dir = Path(bundle_directory)
            models_src_root = PROJECT_ROOT / _root_dir / "models"

            if artifact['type'] == ModelType.CONTAINER.value:
                shutil.copytree(str(models_src_root / artifact['run_info']['directory']),
                                str(bundle_dir / artifact['run_info']['directory']))
            else:
                if artifact['type'].lower() == "workflow":
                    models_in_workflow = artifact.get('run_info', {}).get(
                        'models', [])
                    artifact_in_workflow = [a for a in self._artifacts if
                                            a['id'] in models_in_workflow]
                    for a in artifact_in_workflow:
                        self._copy_artifacts(bundle_directory, _root_dir, a)

                for m in artifact.get('run_info', {}).get('models', []):
                    if m == "orchestrator.py":
                        # Skip orchestrator as it will be generated separately for each artifact, can be enhanced to be more dynamic based on artifact type
                        continue
                    src, dst = str(models_src_root / m), str(bundle_dir / m)
                    shutil.copy2(src, dst)
                    self._logger.debug(f"Copied '{src}' to '{dst}'")

        except NotADirectoryError as e:
            self._logger.error(e)
            raise e

    def _generate_container(self, bundle_path: Path, experiment_root_directory,
        artifact: dict):
        if artifact["type"].lower() in [ModelType.CONTAINER.value, ModelType.CONNECTOR.value]:
            # Handle container artifacts separately
            return None
        data_src_root = PROJECT_ROOT / experiment_root_directory / "data"
        content = ["FROM python:3.12-slim\n", "WORKDIR /app\n"]
        content += self._generate_docker_copy_cmds(artifact)
        run_cmds = self._generate_docker_run_cmds(artifact)
        exec_cmd, exec_file = self._generate_docker_exec_cmds(artifact)
        content += [f"RUN {"; ".join(set(run_cmds))}\n"]

        if artifact['type'] == ModelType.FMU.value:
            data_file_source = artifact.get('run_info', {}).get('source', "")
            shutil.copy2(str(data_src_root / data_file_source),
                         str(bundle_path / data_file_source))

            cfg = utils.load_config("modules/configs/services.conf")
            artifact_cfg = cfg.get(artifact['id'], {})
            param_cfg = artifact_cfg.get("params", {})

            shutil.copy2(PROJECT_ROOT / "modules/templates/fmu_orchestrator",
                         bundle_path / "fmu_orchestrator")
            template_vars = {
                '__CLASS_NAME__': self._get_class_name(artifact['id']),
                '__CLASS_PATH__': artifact['id'],
                "__EXECUTION_INTERVAL__": str(param_cfg.get("interval", "30"))
            }
            self._setup_container_template("fmu_orchestrator", template_vars,
                                           bundle_path)

            content += [f"CMD [\"{exec_cmd}\", \"fmu_orchestrator.py\"]"]
        else:
            shutil.copy2(PROJECT_ROOT / "modules/templates/orchestrator",
                         bundle_path / "orchestrator")
            template_vars = {
                '__CLASS_NAME__': self._get_class_name(artifact['id']),
                '__CLASS_PATH__': artifact['id']
            }
            self._setup_container_template("orchestrator", template_vars,
                                           bundle_path)

            content += [f"CMD [\"{exec_cmd}\", \"orchestrator.py\"]"]

        docker_file = bundle_path / f"{artifact['id']}.Dockerfile"
        self._write_as_json(str(docker_file), content)
        # self._logger.info(f"Created Dockerfile at {docker_file}")
        return None

    def _setup_container_template(self, filename: str, template_var_dict: dict,
        bundle_path: Path, extension: str = "py"):
        template_text = ""
        with (open(str(bundle_path / filename)) as f):
            template_text = f.read()

        for v in template_var_dict.keys():
            template_text = template_text.replace(v, template_var_dict[v])

        with open(str(bundle_path / filename), "w") as f:
            f.write(template_text)

        # Define the current and new file paths
        old_file_path = bundle_path / filename
        new_extension = f".{extension}"

        # Create a new path object with the desired extension
        new_file_path = old_file_path.with_suffix(new_extension)

        try:
            old_file_path.rename(new_file_path)

        except FileNotFoundError:
            self._logger.error(
                f"Error: The file {old_file_path.name} was not found.")

        except FileExistsError:
            self._logger.info(
                f"Error: A file named {new_file_path.name} already exists.")

    @staticmethod
    def _get_class_name(artifact_id: str) -> str:
        clz_name = artifact_id.split('_')
        return clz_name[0].title() + ''.join(
            word.capitalize() for word in clz_name[1:])

    def _generate_manifest(self, bundle_path: Path, selected_artifacts: list[dict]):
        model_artifact = {}
        fmu_artifact = {}
        for artifact in selected_artifacts:
            if ModelType.is_model(artifact['type']):
                model_artifact = artifact
            if artifact['type'].lower() == "fmu":
                fmu_artifact = artifact

        try:
            cfgs = utils.load_config("modules/configs/services.conf")
            content = {"services": {}}
            for artifact in selected_artifacts:
                if artifact["type"].lower() in ['container', 'connector']:
                    # Handle container artifacts separately
                    continue
                content['services'][
                    artifact['id']] = self._generate_service_properties(cfgs,
                                                                        artifact,
                                                                        model_artifact)

            # Add dependency if both FMU and model artifacts are present
            if model_artifact and fmu_artifact:
                content['services'][model_artifact['id']]['depends_on'] = [
                    fmu_artifact['id']]

            # Add networks section
            content['networks'] = {
                "shared_network": {
                    "external": True,
                    "name": "shared_krp_network"
                }
            }

            docker_compose_file = str(bundle_path / "docker-compose.yml")
            self._write_as_yml(docker_compose_file, content)
            # self._logger.info(f"Created {docker_compose_file}")

        except Exception as e:
            self._logger.error(e)
            raise e

    def _generate_configs(self, bundle_path: Path, metrics: dict):
        cfg = {"metrics": metrics,
               "generated_at": datetime.datetime.now(datetime.UTC).isoformat()}

        self._write_as_json(str(bundle_path / "service_config.json"), cfg)

    @staticmethod
    def _generate_service_properties(cfgs: dict, artifact: dict,
        model_artifact: dict = None) -> dict:
        rabbitmq_cfgs = cfgs.get('rabbitmq', {})
        artifact_cfgs = cfgs.get(artifact['id'], {})
        service = {
            "container_name": artifact['id'],
            "build": {
                "context": ".",
                "dockerfile": f"{artifact['id']}.Dockerfile"
            },
            "networks": ["shared_network"],
            "volumes": ["../workspace:/app/workspace"],
            "environment": {
                "RABBIT_HOST": f"{rabbitmq_cfgs.get("ip")}",
                "RABBIT_PORT": f"{rabbitmq_cfgs.get("port")}",
                "RABBIT_USERNAME": f"{rabbitmq_cfgs.get("username")}",
                "RABBIT_PASSWORD": f"{rabbitmq_cfgs.get("password")}",
                "RABBIT_VHOST": f"{rabbitmq_cfgs.get("vhost")}",
                "RABBIT_EXCHANGE_TYPE": f"{rabbitmq_cfgs.get("exchange_type")}",
                "RABBIT_EXCHANGE_NAME": f"{rabbitmq_cfgs.get("exchange_name")}",
            }
        }

        for k in artifact_cfgs.keys():
            service['environment'][k.upper()] = f"{artifact_cfgs.get(k)}"

        if artifact['type'] == ModelType.FMU.value:
            telemetry_file = artifact.get("run_info",{}).get("source", "")
            service['environment']['TELEMETRY_FILE'] = f"{telemetry_file}"

            model_artifact_cfgs = cfgs.get(model_artifact['id'], {}) if model_artifact else {}
            service['environment'][
                'RABBIT_WRITE_QUEUE'] = f"{model_artifact_cfgs.get(
                "rabbit_read_queue", "")}"

        run_info = artifact.get('run_info', {})
        if run_info['format'] in ["joblib", "pickle", "pkl"]:
            for model in run_info.get('models', []):
                if model.endswith('.pkl') or model.endswith(
                    '.joblib') or model.endswith('.pickle'):
                    service['environment']['PREDICTOR_MODEL_FILE'] = f"{model}"
        return service

    def _write_provenance(self, bundle_path:Path, artifacts:list):
        prov = {
            "artifacts": artifacts,
            "generated_at": datetime.datetime.now(datetime.UTC).isoformat(),
            "bundle_id": bundle_path.name
        }
        self._write_as_json(str(bundle_path / "provenance.json"), prov)

    @staticmethod
    def _write_as_json(filename: str, content: list | dict | str, mode: str = "w") -> None:
        if isinstance(content, dict):
            with open(filename, mode) as f:
                json.dump(content, f, indent=2)
        else:
            with open(filename, mode) as _f:
                _f.write("".join(content))

    @staticmethod
    def _write_as_yml(filename: str, content: list | dict | str, mode: str = "w") -> None:
        if isinstance(content, dict):
            with open(filename, mode) as f:
                yaml.dump(content, f, indent=2, sort_keys=False)
        else:
            with open(filename, mode) as _f:
                _f.write("".join(content))

    @staticmethod
    def _generate_docker_copy_cmds(artifact: dict) -> list[str]:
        _cmds = {"COPY requirements.txt .\n"}

        # TODO::For RabbitMQ connectivity, can be enhanced to be more dynamic based on artifact type
        if artifact['type'] == ModelType.FMU.value:
            _cmds.add("COPY fmu_orchestrator.py ./\n")
            _cmds.add(
                f"COPY {artifact.get("run_info", {}).get("source", "")} ./\n")
        else:
            _cmds.add("COPY orchestrator.py ./\n")

        for m in artifact.get('run_info', {}).get('models', []):
            _cmds.add(f"COPY {m} ./\n")

        _cmds.add("COPY modules ./modules\n")
        return list(_cmds)

    @staticmethod
    def _generate_docker_run_cmds(artifact: dict) -> list[str]:
        _cmds = {
            "pip install --no-cache-dir --trusted-host pypi.org --trusted-host files.pythonhosted.org --disable-pip-version-check -r requirements.txt"}
        for m in artifact.get('run_info', {}).get('models', []):
            if m.endswith('.pkl') or m.endswith('.joblib') or m.endswith('.pickle'):
                _cmds.add(f"chmod +r /app/{m}")
        return list(_cmds)

    @staticmethod
    def _generate_docker_exec_cmds(artifact: dict) -> tuple[str, str]:
        exec_cmd, exec_file = "", ""
        run_info = artifact.get('run_info')
        if run_info:
            exec_cmd = run_info.get('runtime')
        if run_info and len(run_info.get('models', [])) > 0:
            exec_file = run_info.get('models')[0]
            if run_info.get('models')[0].endswith('.joblib') or run_info.get('models')[0].endswith('.pkl') or \
                    run_info.get('models')[0].endswith('.pickle'):
                exec_file = str(run_info.get('models')[0]).replace(run_info.get('models')[0].split(".")[-1], 'py')
        return exec_cmd, exec_file

    @staticmethod
    def _generate_docker_cmd_content(artifact: dict) -> tuple[
        list[str], list[str]]:
        _cmds, _mod_files = set(), set()
        for m in artifact.get('run_info', {}).get('models', []):
            if m.endswith('.py'):
                _cmds.add(f"\"{artifact["run_info"]["runtime"]}\"")
                _mod_files.add(f"\"{m}\"")
        return list(_cmds), list(_mod_files)

