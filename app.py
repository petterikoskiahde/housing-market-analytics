"""Helsinki price map. Run with: streamlit run app.py"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import transform

FREQUENCIES = {"Vuosi": "yearly", "Neljännes": "quarterly"}
PRICE_COLORS = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
GREY = "#bdbdbd"
BLUE = "#257de0"
ORANGE = "#f47230"
DARK = "#191919"
SOURCE = (
    "Lähde: Tilastokeskus, osakeasuntojen hinnat (taulukot 13mu ja 13mt) "
    "ja postinumeroalueet. Aineistoa on muokattu. Lisenssi CC BY 4.0."
)


@st.cache_data
def load_data(modified):
    """'modified' is the file time, so new data is picked up after a refresh."""
    return pd.read_parquet(transform.PRICES_FILE), transform.read_json(transform.AREAS_FILE)


def number(value):
    return f"{value:,.0f}".replace(",", " ")


def price_text(row):
    if row["status"] == "confidential":
        return "salattu (liian vähän kauppoja)"
    if row["status"] == "no_data":
        return "ei tietoa"
    return f"{number(row['mean_price'])} €/m²"


def hover_text(row):
    lines = [
        f"<b>{row['postal_code']} {row['name']}</b>",
        f"Keskihinta: {price_text(row)}",
        f"Kauppoja: {'ei tietoa' if pd.isna(row['sales']) else number(row['sales'])}",
    ]
    if row["few_sales"]:
        lines.append("⚠ Vähän kauppoja, epävarma")
    return "<br>".join(lines)


def draw_map(view, geojson, selected_code):
    def add_areas(rows, **style):
        fig.add_trace(go.Choroplethmap(
            geojson=geojson,
            featureidkey="properties.posti_alue",
            locations=rows["postal_code"],
            text=rows["hover"],
            hovertemplate="%{text}<extra></extra>",
            # Do not fade the other areas after a click.
            selected_marker_opacity=0.75,
            unselected_marker_opacity=0.75,
            marker_opacity=0.75,
            **style,
        ))

    fig = go.Figure()
    has_price = view["status"] == "ok"
    missing = view[~has_price]
    add_areas(missing, z=[0] * len(missing), colorscale=[GREY, GREY], showscale=False,
              marker_line={"color": "white", "width": 1})
    # Few-sales areas are drawn last so that their orange border stays on top.
    for few_sales, border in [(False, {"color": "white", "width": 1}),
                              (True, {"color": ORANGE, "width": 2.5})]:
        rows = view[has_price & (view["few_sales"] == few_sales)]
        add_areas(rows, z=rows["mean_price"].astype(float), coloraxis="coloraxis", marker_line=border)

    outline = [f for f in geojson["features"] if f["properties"]["posti_alue"] == selected_code]
    fig.update_layout(
        map={
            "style": "carto-positron",
            "center": {"lat": 60.21, "lon": 25.0},
            "zoom": 10,
            "layers": [{
                "sourcetype": "geojson",
                "source": {"type": "FeatureCollection", "features": outline},
                "type": "line",
                "color": DARK,
                "line": {"width": 4},
            }],
        },
        coloraxis={
            "colorscale": PRICE_COLORS,
            "colorbar": {"title": "Keskihinta<br>€/m²", "thickness": 14, "tickformat": ",.0f"},
        },
        separators=", ",
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        height=600,
        uirevision="keep",  # keep zoom and position when filters change
    )
    return fig


def draw_history(history):
    """Line of mean prices. Missing periods are gaps, few-sales points are hollow."""
    fig = go.Figure(go.Scatter(
        x=history["label"],
        y=history["mean_price"].astype(float),
        mode="lines+markers",
        connectgaps=False,
        line={"color": BLUE, "width": 2},
        marker={
            "size": 9,
            "color": ["white" if few else BLUE for few in history["few_sales"]],
            "line": {"color": BLUE, "width": 2},
        },
        text=history["hover"],
        hovertemplate="%{text}<extra></extra>",
    ))
    fig.update_layout(
        yaxis={"title": "Keskihinta €/m²", "tickformat": ",.0f"},
        xaxis={"type": "category", "categoryorder": "array",
               "categoryarray": history["label"], "nticks": 18},
        separators=", ",
        height=340,
        margin={"l": 0, "r": 0, "t": 10, "b": 0},
    )
    return fig


def period_label(period, preliminary):
    return f"{period}*" if preliminary else period


def select_clicked_area():
    points = st.session_state["map"]["selection"]["points"]
    if points:
        st.session_state["area"] = points[0]["location"]


st.set_page_config(page_title="Helsingin asuntohinnat", layout="wide")
st.title("Helsingin asuntohinnat postinumeroalueittain")

if not transform.PRICES_FILE.exists() or not transform.AREAS_FILE.exists():
    st.error("Aineisto puuttuu. Aja ensin: python fetch.py")
    st.stop()

prices, geojson = load_data(transform.PRICES_FILE.stat().st_mtime)
areas = transform.area_names(geojson)
names = areas.set_index("postal_code")["name"]

# --- Filters ---
col_frequency, col_period, col_type = st.columns(3)
frequency = FREQUENCIES[col_frequency.radio("Aikaväli", FREQUENCIES, horizontal=True)]
rows = prices[prices["frequency"] == frequency]
preliminary = rows.groupby("period")["preliminary"].any()
period = col_period.selectbox(
    "Vuosi" if frequency == "yearly" else "Neljännes",
    sorted(preliminary.index, reverse=True),
    format_func=lambda p: period_label(p, preliminary[p]),
)
building_types = list(rows["building_type"].unique())
building_type = col_type.selectbox("Talotyyppi", building_types, index=1)

if frequency == "quarterly":
    st.info(f"Tilastokeskuksen neljännestaulukko on arkistoitu. "
            f"Viimeinen neljännes on {preliminary.index.max()}.")
if preliminary[period]:
    st.warning(f"{period}* on ennakkotieto ja voi vielä muuttua.")

# --- Map ---
view = transform.join_prices(areas, prices, frequency, period, building_type)
view["hover"] = view.apply(hover_text, axis=1)
selected_code = st.session_state.setdefault("area", "00100")

st.plotly_chart(
    draw_map(view, geojson, selected_code),
    key="map", on_select=select_clicked_area, selection_mode="points",
    config={"scrollZoom": True},
)
st.caption(
    f"Hinnat ovat keskiarvoja, eivät mediaaneja. Hinta on {(view['status'] == 'ok').sum()} "
    f"alueella {len(view)}:stä. **Harmaa**: hinta salattu tai puuttuu. "
    f"**Oranssi reuna**: alle {transform.FEW_SALES_LIMIT} kauppaa, hinta on epävarma. "
    "Napsauta aluetta nähdäksesi sen historian."
)

# --- History of one area ---
area = st.selectbox("Alue", areas["postal_code"], key="area",
                    format_func=lambda code: f"{code} {names[code]}")
history = rows[(rows["postal_code"] == area) & (rows["building_type"] == building_type)]
history = history.sort_values("period").assign(name=names[area])

st.subheader(f"{area} {names[area]}: {building_type.lower()}")
if not (history["status"] == "ok").any():
    st.info("Tälle alueelle ja talotyypille ei ole julkaistu yhtään hintaa.")
else:
    history["label"] = [period_label(p, x) for p, x in zip(history["period"], history["preliminary"])]
    history["hover"] = history["label"] + "<br>" + history.apply(hover_text, axis=1)
    st.plotly_chart(draw_history(history), key="history")
    st.caption(
        f"Ontto piste: alle {transform.FEW_SALES_LIMIT} kauppaa. Katkos: hinta salattu tai puuttuu. "
        "Tähti (*): ennakkotieto."
    )
st.warning(
    "Tilasto on tarkoitettu alueiden hintatasojen vertailuun, ei hintojen muutoksen mittaamiseen. "
    "Keskihinta vaihtelee myös sen mukaan, millaisia asuntoja kulloinkin myydään."
)

# --- Table and join check ---
with st.expander("Näytä taulukkona"):
    table = view.assign(Hinta=view.apply(price_text, axis=1))
    st.dataframe(
        table[["postal_code", "name", "mean_price", "sales", "Hinta", "few_sales"]].rename(columns={
            "postal_code": "Postinumero", "name": "Alue", "mean_price": "Keskihinta €/m²",
            "sales": "Kauppoja", "Hinta": "Hintatieto", "few_sales": "Epävarma",
        }),
        hide_index=True,
    )
with st.expander("Postinumerot, joita ei voitu yhdistää"):
    unjoined = transform.unjoined_codes(areas, prices)
    st.write("Hintatieto ilman kartta-aluetta:", ", ".join(unjoined["missing_from_map"]) or "ei yhtään")
    st.write("Kartta-alue ilman hintariviä:",
             ", ".join(f"{c} {names[c]}" for c in unjoined["missing_from_prices"]) or "ei yhtään")

st.caption(SOURCE)
