import pandas as pd
import numpy as np
from scipy.integrate import solve_ivp
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import MinMaxScaler
from modules.utils import resource_file_path

TELEMETRY_TRAIN_DATASET = "beer_fermentation/data/telemetry_train.csv"
TELEMETRY_VAL_DATASET = "beer_fermentation/data/telemetry_val.csv"


def fun_init(x, theta, u):
    # Assigning state variables
    [X, S, P, O2] = x

    # Variable manipulee
    [T] = u

    # Parameter assignment
    [mumax, ms, Ks, Yxs, Yps, YO2s, qO2max, KO2ini, Ket, KO2, V] = theta

    # System of differential equations
    mu = mumax * (S / (S + Ks)) * (Ket / (Ket + P))
    qp = (mu * Yps / Yxs) * (S / (S + Ksp)) * (KO2ini / (KO2ini + O2))
    qO2 = qO2max * (O2 / (KO2 + O2))

    dXdt = mu * X - kd * X
    dSdt = -mu / Yxs * X - qp / Yps * X - ms * X
    dPdt = qp * X
    dO2dt = -qO2 * X

    return [dXdt, dSdt, dPdt, dO2dt]


def dxdt(t, x, theta, t_per):
    u = [T]
    t_per = 0
    # Perturbation
    u = [0.08]

    return fun_init(x, theta, u)


if __name__ == "__main__":
    # Parameters
    mumax = 0.025  # Specific growth rate 1/h
    kd = mumax / 100  # Specific mortality rate  1/h
    Ks = 5  # Yeast affinity rate for the substrate g/L
    Ksp = 1  # Yeast affinity rate for the substrate g/L
    Yxs = 0.045  # Yield g yeasts/g fermentable carbohydrates
    Yps = 0.7  # Yield ethanol/g fermentable carbohydrates
    YO2s = 0.8  # Yield g O2/g fermentable carbohydrates
    qO2max = 2  # O2 consumption rate mmol O2/gDW/h
    KO2ini = 1  # O2 inhibition coefficient on ethanol production mg/L
    Ket = 25  # ETOH inhibition rate on yeast growth mg/L
    KO2 = 0.1  # affinity constant of O2 for yeasts mg/L
    ms = 0  # yeast maintenance rate gS/gX/h
    V = 20.0  # L

    # Variables manipulees
    T = 23  # ˚C

    # Initial conditions
    theta = [mumax, ms, Ks, Yxs, Yps, YO2s, qO2max, KO2ini, Ket, KO2, V]
    u0 = [0.0]
    x0 = [0.4, 150.0, 0.0, 6.0]

    # Simulation time
    tspan = [0, 200]

    # Simulate
    results = solve_ivp(dxdt, tspan, x0, method='RK45', args=(theta, u0), max_step=0.01)

    # Bacteria growth rate
    mu = mumax * (results.y[1] / (results.y[1] + Ks)) * (Ket / (Ket + results.y[2]))
    qp = (mu * Yps / Yxs) * (results.y[1] / (results.y[1] + Ksp)) * (KO2ini / (KO2ini + results.y[3]))

    yeast_scaler = MinMaxScaler(feature_range=(0, 1))
    carbohydrate_scaler = MinMaxScaler(feature_range=(0, 1))
    ethanol_scaler = MinMaxScaler(feature_range=(0, 1))
    o2_scaler = MinMaxScaler(feature_range=(0, 1))
    yield_scaler = MinMaxScaler(feature_range=(0, 1))

    normalized_yeast = yeast_scaler.fit_transform(results.y[0].reshape(-1, 1))
    normalized_carbohydrate = carbohydrate_scaler.fit_transform(results.y[1].reshape(-1, 1))
    normalized_ethanol = ethanol_scaler.fit_transform(results.y[2].reshape(-1, 1))
    normalized_o2 = o2_scaler.fit_transform(results.y[3].reshape(-1, 1))
    normalized_yield = yield_scaler.fit_transform((qp / mu).reshape(-1, 1))

    data = {
        'yeast': np.array(normalized_yeast).reshape(20002, ),  # Yeast concentration (g/L)
        'carbohydrate': np.array(normalized_carbohydrate).reshape(20002, ), # Fermentable carbohydrate concentration (g/L)
        'ethanol': np.array(normalized_ethanol).reshape(20002, ),  # Ethanol concentration (g/L)
        'o2': np.array(normalized_o2).reshape(20002, ),  # Dissolved oxygen concentration (g/L),
        'yield': np.array(normalized_yield).reshape(20002, )
    }

    x_cols, y_col = ['yeast', 'carbohydrate', 'ethanol', 'o2'], "yield"

    df = pd.DataFrame(data)

    X = df.drop(y_col, axis=1)
    y = df[y_col]

    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=.3, random_state=17)

    df_train = pd.DataFrame(X_train, columns=x_cols)
    df_train[y_col] = y_train
    df_train.to_csv(resource_file_path(TELEMETRY_TRAIN_DATASET), mode='w', header=True, index=False)

    df_val = pd.DataFrame(X_val, columns=x_cols)
    df_val[y_col] = y_val
    df_val.to_csv(resource_file_path(TELEMETRY_VAL_DATASET), mode='w', header=True, index=False)

    df_val.head(5)