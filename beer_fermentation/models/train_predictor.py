import os
import joblib
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.metrics import root_mean_squared_error, mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor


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

# use temp, sg, ph, o2, conductivity, pressure as features (windowed)
def create_dataset(_df: pd.DataFrame, x_fields: list, y_target_field: str,
    _window: int = 1) -> tuple[np.ndarray, np.ndarray]:
    _X, _y = [], []
    for i in range(_window, len(_df) - 1):
        win = _df.loc[i - _window: i - 1, x_fields].values.flatten()
        _X.append(win)
        _y.append(_df.loc[i + 1, y_target_field])

    return np.array(_X), np.array(_y)

if __name__ == "__main__":
    os.makedirs('../data', exist_ok=True)

    predictor_file_path = "beer_fermentation/models/fermentation_yield_predictor.joblib"
    file_path = Path(predictor_file_path)

    if file_path.is_file():
        print(f"The file {file_path} exists and is a file.")
    else:
        print(f"The file {file_path} does not exist or is not a file.")
        # Create file
        file_path.touch(exist_ok=True)

    filename = resource_file_path("beer_fermentation/models/fermentation_yield_predictor.joblib")
    df = pd.read_csv(resource_file_path("beer_fermentation/data/telemetry_train.csv"))
    X, y = create_dataset(df, ['yeast', 'carbohydrate', 'ethanol', 'o2'],
                          "yield")

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25,
                                                        random_state=17)
    model = MLPRegressor(hidden_layer_sizes=(64, 32), max_iter=500,
                         random_state=17)
    model.fit(X_train, y_train)

    # Make predictions
    y_pred = model.predict(X_test)

    # Store model
    joblib.dump(model, filename)

    rmse_value = root_mean_squared_error(y_test, y_pred)
    mse_value = mean_squared_error(y_test, y_pred)

    print(
        f"Reported model assessment\nRMSE: {rmse_value: .04f}, MSE: {mse_value: .04f}")
    experiment_id = "predictive_analytics_9f8b7c6d"
    service_name = experiment_id.rsplit('_', 1)[0]
    print(service_name)