
import pandas as pd

print("Debut de la verification...", flush=True)

files = [
    "processed_train.parquet",
    "processed_test.parquet"
]

for file in files:
    print(f"\nAnalyse de : {file}", flush=True)

    df = pd.read_parquet(file)

    print("Total lignes :", len(df))
    print("Lignes uniques :", len(df.drop_duplicates()))
    print("Doublons exacts :", df.duplicated().sum())

    if "record_id" in df.columns:
        print("record_id uniques :", df["record_id"].nunique())

    print("Colonnes :", df.columns.tolist())

print("\nVerification terminee !")
