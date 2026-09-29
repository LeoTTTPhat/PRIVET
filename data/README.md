# Datasets

Raw data is not included. Three public sources are used; the traffic data and
the 4G/LTE traces are downloaded automatically the first time a script needs
them, and UCI HAR is downloaded by hand.

| Source | Used by | How it is obtained | Expected location |
|---|---|---|---|
| METR-LA and PEMS-BAY traffic speeds, Hugging Face datasets `witgaw/METR-LA` and `witgaw/PEMS-BAY` | every traffic study | downloaded by `scripts/run_traffic_experiment.py` when missing | `data/raw/traffic/METR-LA/{train,validation,test}.parquet`, same for `PEMS-BAY` |
| 4G/LTE throughput logs recorded on routes in Ghent, Belgium (van der Hooft et al., 2016) | wireless-trace regime and closed-loop study | downloaded from `https://users.ugent.be/~jvdrhoof/dataset/logs/logs_all.zip` when missing | `data/raw/wireless_4g/report_*.log` |
| UCI Human Activity Recognition Using Smartphones | every UCI HAR study | manual download, below | `data/raw/uci_har/UCI HAR Dataset/` |

## UCI HAR

1. Download the dataset from the UCI Machine Learning Repository:
   <https://archive.ics.uci.edu/dataset/240/human+activity+recognition+using+smartphones>.
2. Extract it, including the inner `UCI HAR Dataset.zip` if the download
   contains one, so that this file exists:

   ```text
   data/raw/uci_har/UCI HAR Dataset/train/X_train.txt
   ```

The loaders read `train/` and `test/` (features, labels, and subject IDs) from
that folder; each of the 21 training subjects becomes one data owner.

## Layout after the first run

```text
data/
  raw/
    uci_har/
      UCI HAR Dataset/
        train/
        test/
    traffic/
      METR-LA/
        train.parquet
        validation.parquet
        test.parquet
      PEMS-BAY/
        train.parquet
        validation.parquet
        test.parquet
    wireless_4g/
      report_*.log
```

Each dataset remains subject to its provider's terms of use.
