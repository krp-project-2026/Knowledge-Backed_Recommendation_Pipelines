# Knowledge-Based_Recommendation_Pipeline

This repository contains the code and resources necessary to replicate the experiments and results presented in the paper _"Towards Digital Twin Service Engineering as Model-Driven Refinement: From Service Intent to Executable Prototypes"_.

The goal of this work is to develop a recommendation pipeline that leverages ontology/knowledge graphs, quality-to-metric formalization and artifact recommendation to engineer digital twins.

## Quick Overview

- Language: Python (primary)
- Other technologies: Java, Maven, Gradle, Docker, RabbitMQ, Jupyter
- Target OS (documented here): Windows / macOS

## Requirements

Ensure you have the following installed:

- [Python 3.11+](https://www.python.org/downloads/)
- [pip](https://pip.pypa.io/en/stable/installation/)
- [Jupyter Notebook](https://jupyter.org/)
- [Docker + Docker Compose](https://www.docker.com/get-started/)
- [Git](https://git-scm.com/)

Recommended (macOS):

- Install the above software via Homebrew or the official Python installer.

## Installation

1. **Clone the repository**:
    ```bash
    git clone <repository-url>
    cd <repository-name>
    ```
2. **Create and activate a virtual environment (optional but recommended)**:
    ```bash
    python -m venv krp_env
    ```
    - On Windows:
        ```bash
        .krp_env\Scripts\activate.bat
        ```
    - On macOS/Linux:
        ```bash
        source krp_env/bin/activate
        ```
3. **Install the required Python packages**:
    ```bash
    pip install -r requirements.txt
    ```
4. To `deactivate` the virtual environment run the command:
    ```bash
    deactivate
    ```

## Running the Experiments (high level steps)

1. Start Jupyter Notebook:

```bash
  jupyter notebook
 ```

2. Start Docker Desktop:

```bash
  docker desktop start
 ```

3. Open the notebook(s) [`Beer_Fermentation_Experiment.ipynb`](Beer_Fermentation_Experiment.ipynb) or [`Incubator_Experiment.ipynb`](Incubator_Experiment.ipynb) and follow the instructions in the notebooks to run the experiment.
   The notebook will:
    1. Load the ontology and data into the Fuseki server;
    2. Start RabbitMQ server using Docker Compose;
    3. Create a `service_request`;
    4. Call the recommendation pipeline microservices to generate the recommendation scaffolding;
    5. Generate `semantic_profile.json`, `metric_profile.json`, and `recommendation_profile.json` under
       `{use_case}/outputs/{experiment_id}/profiles/`;
    6. All these steps illustrates the methodology discussed in the paper;


4. To manually start Fuseki server and load the ontology and data:
    - Navigate to [`modules/ontology/`](modules/ontology) directory and follow the instructions described in [`README.md`](modules/ontology/README.md);


5. To manually start RabbitMQ server:
    - Return to the root directory and navigate to the `modules/rabbitmq_server/` directory and run:
      ```bash
      docker compose up --detach --build
      ```

## Directory Structure

```plaintext
├── Knowledge-Based_Recommmendation_Pipeline/
│   ├── Beer_Fermentation_Experiment.ipynb   
│   ├── Incubator_Experiment.ipynb
│   ├── requirements.txt                                
│   ├── .gitignore                                   
│   ├── README.md                                    
│   ├── beer_fermentation/
│   │   ├── data/           
│   │   ├── models/            
│   │   └── outputs/
│   ├── incubator/
│   │   ├── data/                                    
│   │   ├── models/                                     
│   │   └── outputs/                 
│   ├── modules/
│   │   ├── configs/
│   │   ├── ontology/
│   │   ├── rabbitmq_server/
│   │   ├── artifacts.py   
│   │   ├── rabbitmq.py                                
│   │   ├── knowledge_graph.py                      
│   │   ├── layers.py
│   └─  └── utils.py 
```

Key locations:

- [`beer_fermentation/`](beer_fermentation) — Experiment data, models and outputs for `Beer Fermentation Sampling` use case
- [`incubator/`](incubator) — Experiment data, models and outputs for `Incubator` use case
- [`modules/`](modules) — Core Python modules used by the pipeline
- [`modules/layers.py`](modules/layers.py) — Core Python modules for the recommendation pipeline layers (semantic, metric, recommendation and scaffold generation)
- [`modules/ontology/`](modules/ontology) — OML ontology declaration and configuration for the Fuseki server hosting the knowledge graph
- [`modules/rabbitmq_server/`](modules/rabbitmq_server) — Docker compose for the RabbitMQ Server

## Configuration & Notes

- Ports commonly used:
    - Fuseki: `3030`
    - RabbitMQ: `5672` (amqp), `15672` (management)
- If a port conflict occurs, stop other services or change port mappings in the appropriate compose/config file.
- The notebook automates most steps; consult [`modules/ontology/README.md`](modules/ontology/README.md) for manual Fuseki setup.

## Troubleshooting

- "Ports in use" errors: stop processes using `3030`, `5672`, or `15672`.
- Docker not starting: ensure Docker Desktop is installed and has permissions on macOS.
- Python dependency issues: confirm virtual environment is active and `pip install -r requirements.txt` completed
  without errors.

## License

This repository is shared under the MIT License. See [`LICENSE`]() for details.

## Citation
To cite this work use:
```bibtex
    @article{Author2026Towards,
      title={Towards Digital Twin Service Engineering as Model-Driven Refinement: From Service Intent to Executable Prototypes},
      author={Author Name},
      year={2026},
      abstract = {}
    }
```