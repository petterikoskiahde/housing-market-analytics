"""Clean the raw Statistics Finland files into one price table and one map file."""
import json
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"
RAW_DIR = DATA_DIR / "raw"
PRICES_FILE = DATA_DIR / "prices.parquet"
AREAS_FILE = DATA_DIR / "areas.geojson"

# Our own rule of thumb, not an official limit.
FEW_SALES_LIMIT = 20

CONFIDENTIAL = "..."
NO_DATA = "."


def find_code(codes, prefix):
    """Find the one code that starts with prefix (the endings change over time)."""
    matches = [code for code in codes if code.startswith(prefix)]
    if len(matches) != 1:
        raise LookupError(f"Expected one code starting with '{prefix}', got {matches}")
    return matches[0]


def to_number(column):
    """Turn '.' and '...' into missing values. Any other text is an error."""
    return pd.to_numeric(column.mask(column.isin([CONFIDENTIAL, NO_DATA]))).astype("Int64")


def clean_prices(raw, frequency):
    """One row per period, postal code and building type."""
    columns = [column["code"] for column in raw["data"]["columns"]]
    rows = [row["key"] + row["values"] for row in raw["data"]["data"]]
    table = pd.DataFrame(rows, columns=columns, dtype="str")

    period = find_code(columns, "timeperiod")
    postal_code = find_code(columns, "postinumeroalue")
    building_type = find_code(columns, "talotyyppi")
    price = find_code(columns, "keskihinta")
    sales = find_code(columns, "lkm")

    # code -> label for every variable, e.g. {"2026Q1": "2026Q1*"}
    labels = {
        variable["code"]: dict(zip(variable["values"], variable["valueTexts"]))
        for variable in raw["metadata"]["variables"]
    }

    status = table[price].map({CONFIDENTIAL: "confidential", NO_DATA: "no_data"}).fillna("ok")
    clean = pd.DataFrame({
        "frequency": frequency,
        "period": table[period],
        "postal_code": table[postal_code],
        "building_type": table[building_type].map(labels[building_type]),
        "mean_price": to_number(table[price]),
        "sales": to_number(table[sales]),
        "status": status,
        "preliminary": table[period].map(labels[period]).str.endswith("*"),
    })
    few_sales = (clean["sales"] < FEW_SALES_LIMIT).fillna(True).astype(bool)
    clean["few_sales"] = (clean["status"] == "ok") & few_sales
    return clean


def area_names(geojson):
    """Postal codes and names of the map areas."""
    areas = [feature["properties"] for feature in geojson["features"]]
    return pd.DataFrame({
        "postal_code": [area["posti_alue"] for area in areas],
        "name": [area["nimi"] for area in areas],
    }).sort_values("postal_code", ignore_index=True)


def join_prices(areas, prices, frequency, period, building_type):
    """One row for every map area. Areas without a price row get status 'no_data'."""
    selected = prices[
        (prices["frequency"] == frequency)
        & (prices["period"] == period)
        & (prices["building_type"] == building_type)
    ]
    joined = areas.merge(selected, on="postal_code", how="left", validate="one_to_one")
    joined["status"] = joined["status"].fillna("no_data")
    joined["few_sales"] = joined["few_sales"].eq(True)
    return joined


def unjoined_codes(areas, prices):
    """Postal codes found in only one of the two sources."""
    on_map = set(areas["postal_code"])
    in_prices = set(prices["postal_code"])
    return {
        "missing_from_map": sorted(in_prices - on_map),
        "missing_from_prices": sorted(on_map - in_prices),
    }


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    prices = pd.concat(
        [clean_prices(read_json(RAW_DIR / f"prices_{f}.json"), f) for f in ("yearly", "quarterly")],
        ignore_index=True,
    )
    geojson = read_json(RAW_DIR / "areas.geojson")
    areas = area_names(geojson)

    prices.to_parquet(PRICES_FILE, index=False)
    AREAS_FILE.write_text(json.dumps(geojson, ensure_ascii=False), encoding="utf-8")

    print(f"\n{len(prices)} price rows, {len(areas)} map areas")
    unjoined = unjoined_codes(areas, prices)
    print("Price rows without a map area:", unjoined["missing_from_map"] or "none")
    print("Map areas without price rows: ", unjoined["missing_from_prices"] or "none")


if __name__ == "__main__":
    main()
