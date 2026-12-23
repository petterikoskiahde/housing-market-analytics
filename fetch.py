"""Download price data and postal code areas from Statistics Finland.

    python fetch.py            use cached raw files if they exist
    python fetch.py --refresh  download everything again
"""
import argparse
import json
from pathlib import Path

import requests

import transform

RAW_DIR = Path(__file__).parent / "data" / "raw"

PXWEB = "https://pxdata.stat.fi/PxWeb/api/v1/fi"
# 13mt (quarterly) was moved to the archive database in 2026, so look in both.
FOLDERS = ["StatFin/ashi", "StatFin_Passiivi/ashi"]
TABLES = {"yearly": "13mu", "quarterly": "13mt"}

WFS = "https://geo.stat.fi/geoserver/postialue/wfs"
HELSINKI = "091"


def get_json(url, **kwargs):
    response = requests.get(url, timeout=60, **kwargs)
    response.raise_for_status()
    return response.json()


def find_table_url(table_id):
    """File names vary (e.g. 'statin_pas_13mt.px'), so find the table by its title."""
    for folder in FOLDERS:
        for table in get_json(f"{PXWEB}/{folder}/"):
            if table["text"].startswith(f"{table_id} "):
                return f"{PXWEB}/{folder}/{table['id']}"
    raise LookupError(f"Table {table_id} was not found in {FOLDERS}")


def find_postal_variable(metadata):
    for variable in metadata["variables"]:
        if "00100" in variable["values"]:
            return variable
    raise LookupError("No postal code variable in the table metadata")


def helsinki_codes(postal_variable):
    """Value texts look like '00100  Helsinki keskusta - Etu-Töölö (Helsinki)'."""
    pairs = zip(postal_variable["values"], postal_variable["valueTexts"])
    codes = [code for code, text in pairs if text.strip().endswith("(Helsinki)")]
    if not codes:
        raise LookupError("No Helsinki postal codes in the table metadata")
    return codes


def fetch_table(table_id):
    """Return the metadata and all Helsinki rows of one price table."""
    url = find_table_url(table_id)
    metadata = get_json(url)
    postal = find_postal_variable(metadata)

    query = []
    for variable in metadata["variables"]:
        values = helsinki_codes(postal) if variable is postal else variable["values"]
        selection = {"filter": "item", "values": values}
        query.append({"code": variable["code"], "selection": selection})

    # The "json" format keeps the '.' and '...' symbols of missing cells.
    body = {"query": query, "response": {"format": "json"}}
    response = requests.post(url, json=body, timeout=120)
    response.raise_for_status()
    return {"url": url, "metadata": metadata, "data": response.json()}


def fetch_areas():
    """Return Helsinki postal code areas as GeoJSON in EPSG:4326."""
    return get_json(WFS, params={
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": "postialue:pno",
        "outputFormat": "application/json",
        "srsName": "EPSG:4326",
        "cql_filter": f"kunta='{HELSINKI}'",
    })


def cached(name, download, refresh):
    path = RAW_DIR / name
    if path.exists() and not refresh:
        print(f"cached      {path.name}")
        return
    content = download()  # if this fails, the old file stays untouched
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    print(f"downloaded  {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refresh", action="store_true", help="download everything again")
    args = parser.parse_args()

    for frequency, table_id in TABLES.items():
        cached(f"prices_{frequency}.json", lambda: fetch_table(table_id), args.refresh)
    cached("areas.geojson", fetch_areas, args.refresh)
    transform.main()


if __name__ == "__main__":
    main()
