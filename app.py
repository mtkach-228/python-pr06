"""Панель PY-D5P над kino.db: віджети, форма awards, session_state, метрика та графіки."""

import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

DB = Path(__file__).parent / "kino.db"


@st.cache_resource
def zyednannya() -> sqlite3.Connection:
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@st.cache_data
def otryaty_rezhyseriv() -> list[str]:
    rows = zyednannya().execute(
        "SELECT DISTINCT director FROM films ORDER BY director"
    ).fetchall()
    return [r[0] for r in rows]


@st.cache_data
def otryaty_filmy_dlya_formy() -> list[tuple[int, str, int]]:
    rows = zyednannya().execute(
        "SELECT id, title, year FROM films ORDER BY title, year"
    ).fetchall()
    return [(r[0], r[1], r[2]) for r in rows]


@st.cache_data
def mediana_zrizu(rik_vid: int = 1960, rik_do: int = 1989) -> float:
    df_m = pd.read_sql(
        "SELECT duration_min FROM films WHERE year BETWEEN ? AND ? AND duration_min IS NOT NULL",
        zyednannya(),
        params=(rik_vid, rik_do),
    )
    if df_m.empty:
        return 0.0
    return float(df_m["duration_min"].median())


@st.cache_data
def chytaty_filmy(rik_vid: int, rik_do: int, directors: tuple[str, ...]) -> pd.DataFrame:
    sql = """
        SELECT f.id,
               f.title,
               f.year,
               f.director,
               f.duration_min,
               COUNT(v.id)                 AS pereglyadiv,
               COALESCE(SUM(v.viewers), 0) AS glyadachiv,
               COUNT(a.id)                 AS nagorod
        FROM films AS f
        LEFT JOIN views  AS v ON v.film_id = f.id
        LEFT JOIN awards AS a ON a.film_id = f.id
        WHERE f.year BETWEEN ? AND ?
    """
    params: list[object] = [rik_vid, rik_do]

    if directors:
        placeholders = ", ".join(["?"] * len(directors))
        sql += f" AND f.director IN ({placeholders})"
        params.extend(directors)

    sql += """
        GROUP BY f.id, f.title, f.year, f.director, f.duration_min
        ORDER BY f.year DESC, f.title ASC
    """
    return pd.read_sql(sql, zyednannya(), params=tuple(params))


@st.cache_data
def chytaty_glyadachiv_za_misytsyamy(rik_vid: int, rik_do: int, directors: tuple[str, ...]) -> pd.DataFrame:
    sql = """
        SELECT SUBSTR(v.viewed_on, 1, 7) AS misyats,
               SUM(v.viewers)          AS glyadachiv
        FROM views AS v
        JOIN films AS f ON f.id = v.film_id
        WHERE f.year BETWEEN ? AND ?
    """
    params: list[object] = [rik_vid, rik_do]

    if directors:
        placeholders = ", ".join(["?"] * len(directors))
        sql += f" AND f.director IN ({placeholders})"
        params.extend(directors)

    sql += """
        GROUP BY SUBSTR(v.viewed_on, 1, 7)
        ORDER BY misyats ASC
    """
    return pd.read_sql(sql, zyednannya(), params=tuple(params))


@st.cache_data
def chytaty_syri_awards(rik_vid: int, rik_do: int, directors: tuple[str, ...]) -> pd.DataFrame:
    sql = """
        SELECT a.id,
               f.title AS film_title,
               f.year  AS film_year,
               f.director,
               a.festival,
               a.year  AS award_year,
               a.won
        FROM awards AS a
        JOIN films AS f ON f.id = a.film_id
        WHERE f.year BETWEEN ? AND ?
    """
    params: list[object] = [rik_vid, rik_do]

    if directors:
        placeholders = ", ".join(["?"] * len(directors))
        sql += f" AND f.director IN ({placeholders})"
        params.extend(directors)

    sql += " ORDER BY a.id DESC"
    return pd.read_sql(sql, zyednannya(), params=tuple(params))


if "dodano_nagorod" not in st.session_state:
    st.session_state["dodano_nagorod"] = 0
if "ostanniy_zapis" not in st.session_state:
    st.session_state["ostanniy_zapis"] = None

st.set_page_config(page_title="PY-D5P — Кіно та нагороди", layout="wide")
st.title("PY-D5P: Панель кіноданих та нагород (awards)")

with st.sidebar:
    st.header("Фільтри")
    rik_vid, rik_do = st.slider(
        "Діапазон років випуску",
        min_value=1920,
        max_value=2025,
        value=(1960, 1989),
    )
    obranі_rezhysery = st.multiselect(
        "Режисери (кілька одразу)",
        options=otryaty_rezhyseriv(),
        default=[],
        help="Якщо нічого не обрано, фільтр за режисерами не застосовується.",
    )
    pokazaty_syri_awards = st.checkbox(
        "Показувати окремою таблицею сирі рядки таблиці awards",
        value=False,
    )

    st.divider()
    st.write(f"Додано записів у цій сесії: **{st.session_state['dodano_nagorod']}**")
    if st.session_state["ostanniy_zapis"]:
        st.caption(f"Останній доданий запис: {st.session_state['ostanniy_zapis']}")

df = chytaty_filmy(rik_vid, rik_do, tuple(obranі_rezhysery))
med_slice = mediana_zrizu(1960, 1989)

c1, c2 = st.columns(2)
c1.metric("Медіанна тривалість (1960–1989), хв", f"{med_slice:.1f}")
c2.metric("Фільмів у поточній вибірці", len(df))

tab_dani, tab_grafiky, tab_forma = st.tabs(["Дані", "Графіки", "Додати нагороду"])

with tab_dani:
    if df.empty:
        st.info("За обраними фільтрами нічого не знайдено.")
    else:
        st.dataframe(df, width="stretch")

    if pokazaty_syri_awards:
        st.subheader("Сирі рядки таблиці awards")
        df_raw_aw = chytaty_syri_awards(rik_vid, rik_do, tuple(obranі_rezhysery))
        if df_raw_aw.empty:
            st.info("Для поточних фільтрів рядків у таблиці awards немає.")
        else:
            st.dataframe(df_raw_aw, width="stretch")

with tab_grafiky:
    if df.empty:
        st.warning("Немає даних для побудови графіків за поточними фільтрами.")
    else:
        st.subheader("Глядачі за місяцями")
        df_misyatsi = chytaty_glyadachiv_za_misytsyamy(rik_vid, rik_do, tuple(obranі_rezhysery))
        if df_misyatsi.empty:
            st.info("Немає даних про перегляди за обраними фільтрами.")
        else:
            st.line_chart(df_misyatsi.set_index("misyats")["glyadachiv"])

        st.subheader("Топ-10 режисерів за кількістю фільмів")
        top_dir = (
            df.groupby("director", as_index=False)["id"]
            .count()
            .rename(columns={"id": "kilkist_filmiv"})
            .sort_values(["kilkist_filmiv", "director"], ascending=[False, True])
            .head(10)
        )
        st.bar_chart(top_dir.set_index("director")["kilkist_filmiv"])

with tab_forma:
    st.subheader("Новий запис у таблицю awards")
    spysok_filmiv = otryaty_filmy_dlya_formy()
    label_to_id = {f"{title} ({yr}) [id={fid}]": fid for fid, title, yr in spysok_filmiv}

    with st.form("dodaty"):
        obrany_film_label = st.selectbox("Фільм", options=list(label_to_id.keys()))
        festival = st.text_input("Фестиваль", placeholder="Наприклад: Молодість")
        award_year = st.number_input("Рік нагородження", min_value=1920, max_value=2026, value=date.today().year)
        won = st.selectbox("Перемога (won)", options=[0, 1], format_func=lambda v: "1 — Так (переміг)" if v == 1 else "0 — Ні (номінація)")
        nadislano = st.form_submit_button("Додати")

    if nadislano:
        if not festival.strip():
            st.error("Вкажіть назву фестивалю.")
        else:
            fid_val = label_to_id[obrany_film_label]
            fest_val = festival.strip()
            with zyednannya() as conn_app:
                conn_app.execute(
                    "INSERT INTO awards (film_id, festival, year, won) VALUES (?, ?, ?, ?)",
                    (fid_val, fest_val, int(award_year), int(won)),
                )
            st.session_state["dodano_nagorod"] += 1
            st.session_state["ostanniy_zapis"] = f"{obrany_film_label} — {fest_val}, {int(award_year)}, won={int(won)}"
            st.cache_data.clear()
            st.success("Запис додано до таблиці awards.")
