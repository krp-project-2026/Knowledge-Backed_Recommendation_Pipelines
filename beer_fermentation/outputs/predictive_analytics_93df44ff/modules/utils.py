import json
import logging
import os
import csv

from pyhocon import ConfigFactory

def create_file(filename, folder = '.'):
    root_folder = os.path.abspath('') # project root directory
    folder = root_folder + '/' + folder if folder != '.' else root_folder
    if not os.path.exists(folder):
        os.makedirs(folder)

    file_path = os.path.join(folder, filename)
    if not os.path.exists(file_path): # create the file if it does not exist
        with open(file_path, 'x') as file:
            file.write("")

def get_logger(name:str, _file:str="logs", level=logging.INFO) -> logging.Logger:
    create_file(_file)
    logging.basicConfig(
        level=level,
        handlers=[logging.FileHandler(f"{_file}"), logging.StreamHandler()],
        format='%(asctime)s.%(msecs)03d %(levelname)s %(name)s : %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    return logging.getLogger(name)

def load_file_as_json(file_path: str) -> list | dict:
    with open(resource_file_path(file_path)) as f:
        return json.load(f)

def resource_file_path(f):
    python_path = os.environ.get("PYTHONPATH")
    if python_path is None:
        directories = ['.']
    else:
        directories = python_path.split(os.pathsep) + ['.']

    for d in directories:
        filepath = os.path.join(d, f)
        if os.path.exists(filepath):
            return filepath

    print(f"File not found: {f}")
    print("Tried the following directories:")
    print(directories)

    raise ValueError(f"File not found: {f}")

def load_config(config_file_name) -> dict:
    return ConfigFactory.parse_file(resource_file_path(config_file_name))

def save_as_json(file_path: str, content:dict|list|str, mode='w'):
    with open(file_path, mode) as file:
        file.write(json.dumps(content, indent=2))


def json_to_csv(data: list | dict, csv_file, mode='w'):
    try:
        # Extract field names from the first item
        fieldnames = data[0].keys()
        with open(csv_file, mode, newline='', encoding='utf-8') as f_out:
            writer = csv.DictWriter(f_out, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)
    except Exception as e:
        print(f"An error occurred: {e}")


def save_as_csv(file_path: str, content: dict | list | str, mode='w'):
    json_to_csv(content, file_path, mode)
