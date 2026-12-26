
import pandas as pd
import os

data_folder = "data"

files = [
    "orders.csv",
    "customers.csv",
    "stores.csv",
    "riders.csv",
    "experiment_assignment.csv"
]

for file in files:
    path = os.path.join(data_folder, file)

    if os.path.exists(path):
        df = pd.read_csv(path)
        print(f"{file}: {df.shape}")
    else:
        print(f"{file}: File not found!")
