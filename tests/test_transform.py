import pandas as pd
import pytest

import fetch
import transform


def raw_table(rows):
    """A tiny copy of the PxWeb response. rows: (period, postal code, price, sales)"""
    columns = ["timeperiod_q", "postinumeroalue_4", "talotyyppi_6", "keskihinta_x", "lkm_x"]
    return {
        "metadata": {"variables": [
            {"code": "timeperiod_q", "values": ["2025Q4", "2026Q1"], "valueTexts": ["2025Q4", "2026Q1*"]},
            {"code": "talotyyppi_6", "values": ["2"], "valueTexts": ["Kaksiot"]},
        ]},
        "data": {
            "columns": [{"code": code} for code in columns],
            "data": [{"key": [period, code, "2"], "values": [price, sales]}
                     for period, code, price, sales in rows],
        },
    }


@pytest.fixture
def prices():
    return transform.clean_prices(raw_table([
        ("2026Q1", "00100", "7167", "35"),
        ("2026Q1", "00120", "8000", "6"),
        ("2026Q1", "00130", "...", "3"),
        ("2026Q1", "00190", ".", "."),
        ("2025Q4", "00100", "7000", "20"),
    ]), "quarterly")


@pytest.fixture
def areas():
    return pd.DataFrame({"postal_code": ["00100", "00120", "00130", "00190", "00230"],
                         "name": ["A", "B", "C", "D", "E"]})


def test_missing_prices_are_never_zero(prices):
    missing = prices[prices["status"] != "ok"]
    assert list(missing["status"]) == ["confidential", "no_data"]
    assert missing["mean_price"].isna().all()


def test_sales_count_is_kept_when_price_is_confidential(prices):
    assert prices.set_index("postal_code").loc["00130", "sales"] == 3


def test_unknown_symbol_is_an_error():
    with pytest.raises(ValueError):
        transform.clean_prices(raw_table([("2026Q1", "00100", "n/a", "5")]), "quarterly")


def test_few_sales_flag(prices):
    flagged = prices[prices["few_sales"]]
    assert list(flagged["postal_code"]) == ["00120"]  # 20 sales is not flagged


def test_preliminary_flag(prices):
    assert set(prices[prices["preliminary"]]["period"]) == {"2026Q1"}


def test_postal_codes_keep_leading_zeros(prices, tmp_path):
    prices.to_parquet(tmp_path / "prices.parquet")
    saved = pd.read_parquet(tmp_path / "prices.parquet")
    assert saved["postal_code"].str.fullmatch(r"\d{5}").all()
    assert "00100" in set(saved["postal_code"])


def test_join_keeps_every_map_area(areas, prices):
    joined = transform.join_prices(areas, prices, "quarterly", "2026Q1", "Kaksiot")
    assert list(joined["postal_code"]) == list(areas["postal_code"])
    row = joined.set_index("postal_code").loc["00230"]
    assert row["status"] == "no_data"
    assert pd.isna(row["mean_price"])
    assert not row["few_sales"]


def test_unjoined_codes_are_listed(areas, prices):
    result = transform.unjoined_codes(areas[areas["postal_code"] != "00120"], prices)
    assert result == {"missing_from_map": ["00120"], "missing_from_prices": ["00230"]}


def test_helsinki_codes_are_picked_from_metadata():
    variable = {"values": ["00100", "02100"],
                "valueTexts": ["00100  Keskusta (Helsinki)", "02100  Tapiola (Espoo)"]}
    assert fetch.helsinki_codes(variable) == ["00100"]
