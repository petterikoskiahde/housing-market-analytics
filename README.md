# Helsinki housing analytics

A map of Helsinki home prices by postal code, using open data from Statistics Finland.
The app is in Finnish. Personal, non-commercial project.

## Setup (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Mac or Linux, activate with `source .venv/bin/activate`.

## Run

```powershell
python fetch.py          # get the data (add --refresh to download it again)
streamlit run app.py     # start the app
```

Run the tests with `pytest`.

## Files

| File | Purpose |
|---|---|
| `fetch.py` | Downloads the data to `data/raw/`, then runs the cleaning |
| `transform.py` | Cleans prices, joins them to areas, lists postal codes that do not match |
| `app.py` | Streamlit app |
| `data/` | `prices.parquet` and `areas.geojson`. Not in git, recreated by `fetch.py` |

## About the data

- Prices are **means**, not medians, for old flats and terraced houses in housing companies.
- **Yearly** data is table 13mu. It is the default because it has fewer gaps.
- **Quarterly** data is table 13mt. Statistics Finland has moved it to its archive, and it ends at 2026Q1.
- `...` in the source means confidential, and `.` means there is no figure. Both are grey on the map.
- Areas with fewer than 20 sales are marked uncertain. This limit is our own choice
  (`FEW_SALES_LIMIT` in `transform.py`).
- The source marks preliminary periods with `*`, and so does the app.
- The tables compare price **levels** between areas. They are not meant for measuring price change.
- The sales counts are based on asset transfer tax data from 2020 onwards, so earlier counts
  may not be comparable.

Source: Statistics Finland, prices of dwellings in housing companies (13mu, 13mt) and
postal code areas. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The data has been modified.
