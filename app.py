"""Smart Greenhouse AI — personal plant-care platform."""

import html
import importlib.util
import json
import sys

from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


# ---------- Project paths ----------

PROJECT_ROOT = Path(__file__).resolve().parent
SRC = PROJECT_ROOT / "src"
SCRIPTS = PROJECT_ROOT / "scripts"
DATA_DIR = PROJECT_ROOT / "data"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


# ---------- Project imports ----------

from importlib.util import module_from_spec, spec_from_file_location

INFERENCE_PATH = (
    PROJECT_ROOT / "src" / "greenhouse" / "analytics" / "anomaly_inference.py"
)

inference_spec = spec_from_file_location(
    "greenhouse_anomaly_inference",
    INFERENCE_PATH,
)

if inference_spec is None or inference_spec.loader is None:
    raise ImportError(f"Cannot load anomaly inference module: {INFERENCE_PATH}")

inference_module = module_from_spec(inference_spec)
inference_spec.loader.exec_module(inference_module)

run_anomaly_inference = inference_module.run_anomaly_inference

from greenhouse.dashboard_data import (
    load_dashboard_data,
    find_suspicious_readings,
)

from greenhouse.environmental_assessment import (
    assess_environment,
)

from greenhouse.plant_library import (
    CATALOGUE,
    load_workspace,
    save_workspace,
    add_catalogue_plant,
    add_custom_plant,
    delete_plant,
    add_observation,
    set_active_sensor_plant,
)


# ---------- ThingSpeak sync module ----------

SYNC_SCRIPT = SCRIPTS / "sync_thingspeak.py"

spec = importlib.util.spec_from_file_location(
    "greenhouse_sync",
    SYNC_SCRIPT,
)

if spec is None or spec.loader is None:
    raise ImportError(f"Could not load sync script: {SYNC_SCRIPT}")

sync_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync_module)

run_sync = sync_module.run_sync


# ---------- Streamlit configuration ----------

st.set_page_config(
    page_title="Smart Greenhouse AI",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------- Theme ----------

if "theme_choice" not in st.session_state:
    st.session_state.theme_choice = "Auto"

if st.session_state.theme_choice == "Auto":
    current_hour = datetime.now().hour
    dark_mode = current_hour >= 18 or current_hour < 6
else:
    dark_mode = st.session_state.theme_choice == "Dark"

if dark_mode:
    BG, SURFACE, CARD, TEXT, MUTED, BORDER = (
        "#172A24",
        "#20372F",
        "#294238",
        "#F3F1E9",
        "#B9C9BE",
        "#3B554A",
    )
else:
    BG, SURFACE, CARD, TEXT, MUTED, BORDER = (
        "#F3F2EB",
        "#E8EDE7",
        "#FAFAF6",
        "#20372F",
        "#68796C",
        "#D6DED5",
    )

PRIMARY = "#173D32"
ACCENT = "#D5A34A"
PLOT_BG = CARD


# ---------- Styling ----------

st.markdown(
    f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@500;600;700&display=swap');

    :root {{
      --bg:{BG};
      --surface:{SURFACE};
      --card:{CARD};
      --text:{TEXT};
      --muted:{MUTED};
      --border:{BORDER};
      --primary:{PRIMARY};
      --accent:{ACCENT};
    }}

    .stApp {{
      background:var(--bg);
      color:var(--text);
      font-family:'DM Sans',sans-serif;
    }}

    .block-container {{
      max-width:1500px;
      padding-top:1.4rem;
      padding-bottom:3rem;
    }}

    h1,h2,h3 {{
      font-family:'Playfair Display',serif !important;
      color:var(--text) !important;
    }}

    h1 {{
      font-size:2.25rem !important;
      letter-spacing:-.7px;
    }}

    h2 {{
      font-size:1.65rem !important;
    }}

    h3 {{
      font-size:1.25rem !important;
    }}

    p, label, [data-testid="stMarkdownContainer"] {{
      color:var(--text);
    }}

    [data-testid="stSidebar"] {{
      background:var(--surface);
      border-right:1px solid var(--border);
    }}

    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {{
      color:var(--muted);
    }}

    [data-testid="stMetric"] {{
      background:var(--card);
      border:1px solid var(--border);
      border-radius:13px;
      padding:13px 16px;
      min-height:104px;
    }}

    [data-testid="stMetricLabel"] {{
      color:var(--muted) !important;
      font-size:.78rem;
    }}

    [data-testid="stMetricValue"] {{
      color:var(--text) !important;
      font-size:1.65rem;
    }}

    div.stButton > button,
    div.stFormSubmitButton > button {{
      background:var(--primary);
      color:#fff;
      border:1px solid var(--primary);
      border-radius:8px;
      font-weight:600;
      transition:all .18s ease;
    }}

    div.stButton > button:hover,
    div.stFormSubmitButton > button:hover {{
      background:#245846;
      color:#fff;
      border-color:#245846;
      transform:translateY(-1px);
    }}

    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea,
    [data-testid="stSelectbox"] div[data-baseweb="select"] > div,
    [data-testid="stDateInput"] input,
    [data-testid="stNumberInput"] input {{
      background:var(--card);
      color:var(--text);
      border-color:var(--border);
      border-radius:8px;
    }}

    [data-testid="stExpander"] {{
      background:var(--card);
      border:1px solid var(--border);
      border-radius:10px;
    }}

    [data-testid="stDataFrame"],
    [data-testid="stPlotlyChart"] {{
      border-radius:12px;
    }}

    hr {{
      border-color:var(--border) !important;
      margin:1.3rem 0 !important;
    }}

    .eyebrow {{
      font-size:10px;
      font-weight:700;
      letter-spacing:2.1px;
      color:#A47A35;
      text-transform:uppercase;
    }}

    .hero {{
      background:linear-gradient(115deg,var(--surface) 0%,var(--card) 100%);
      border:1px solid var(--border);
      border-radius:18px;
      padding:28px 32px;
      margin:8px 0 24px 0;
      position:relative;
      overflow:hidden;
    }}

    .hero:after {{
      content:'';
      position:absolute;
      width:210px;
      height:210px;
      border-radius:50%;
      border:1px solid rgba(213,163,74,.25);
      right:-65px;
      top:-90px;
      box-shadow:
        0 0 0 22px rgba(213,163,74,.035),
        0 0 0 48px rgba(213,163,74,.025);
    }}

    .hero-title {{
      font-family:'Playfair Display',serif;
      font-size:35px;
      line-height:1.15;
      color:var(--text);
      margin:8px 0 7px;
    }}

    .hero-copy {{
      font-size:14px;
      color:var(--muted);
      margin:0;
    }}

    .section-kicker {{
      font-size:10px;
      letter-spacing:1.7px;
      text-transform:uppercase;
      color:#A47A35;
      font-weight:700;
    }}

    .plant-card {{
      background:var(--card);
      border:1px solid var(--border);
      border-radius:13px;
      overflow:hidden;
      padding:0 0 14px 0;
      height:100%;
      transition:transform .2s ease,border-color .2s ease;
    }}

    .plant-card:hover {{
      transform:translateY(-3px);
      border-color:var(--accent);
    }}

    .plant-card img {{
      width:100%;
      height:165px;
      object-fit:cover;
      display:block;
    }}

    .plant-placeholder {{
      height:165px;
      display:flex;
      align-items:center;
      justify-content:center;
      background:linear-gradient(135deg,var(--surface),var(--card));
      color:var(--muted);
      font-size:12px;
      letter-spacing:.5px;
    }}

    .plant-card-body {{
      padding:13px 15px 0;
    }}

    .plant-card-name {{
      font-family:'Playfair Display',serif;
      font-size:19px;
      color:var(--text);
      margin-bottom:2px;
    }}

    .plant-card-meta {{
      font-size:11px;
      color:var(--muted);
    }}

    .plant-card-desc {{
      font-size:12px;
      color:var(--muted);
      margin-top:9px;
      min-height:34px;
    }}

    .subtle-note {{
      font-size:12px;
      color:var(--muted);
    }}

    .topline {{
      display:flex;
      align-items:center;
      justify-content:space-between;
      gap:12px;
    }}

    a {{
      color:#A47A35 !important;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------- Workspace and data ----------

workspace = load_workspace(DATA_DIR)

workspace.setdefault("active_sensor_plant_id", None)
workspace.setdefault("sensor_assignment_history", [])

profile = workspace["profile"]
plants = workspace["plants"]


def persist():
    save_workspace(DATA_DIR, workspace)


def get_sensor_data():
    try:
        records, summary = load_dashboard_data(PROJECT_ROOT)
        return records, summary, None
    except Exception as exc:
        return [], {}, str(exc)


records, summary, sensor_error = get_sensor_data()

df = pd.DataFrame(records) if records else pd.DataFrame()

if not df.empty:
    df["recorded_at"] = pd.to_datetime(
        df["recorded_at"],
        utc=True,
    )
    df = df.sort_values("recorded_at").reset_index(drop=True)


def safe_text(value):
    return html.escape(str(value or ""))


def render_plant_card(plant, key_prefix="plant"):
    image_path = plant.get("image_path", "")
    image_url = plant.get("image_url", "")

    with st.container():
        if image_path and Path(image_path).is_file():
            st.image(
                image_path,
                use_container_width=True,
            )

        elif image_url:
            try:
                st.image(
                    image_url,
                    use_container_width=True,
                )
            except Exception:
                st.markdown(
                    "<div class='plant-placeholder'>BOTANICAL PROFILE</div>",
                    unsafe_allow_html=True,
                )

        else:
            st.markdown(
                "<div class='plant-placeholder'>BOTANICAL PROFILE</div>",
                unsafe_allow_html=True,
            )

        st.markdown(
            f"""
            <div class="plant-card">
              <div class="plant-card-body">
                <div class="plant-card-name">
                    {safe_text(plant.get('name'))}
                </div>
                <div class="plant-card-meta">
                    {safe_text(plant.get('scientific_name'))}
                </div>
                <div class="plant-card-meta">
                    {safe_text(plant.get('environment'))}
                    ·
                    {safe_text(plant.get('category'))}
                </div>
                <div class="plant-card-desc">
                    {safe_text(plant.get('description'))}
                </div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.expander("Plant details", expanded=False):
            st.write("**Care guidance**")
            st.write(
                plant.get("care")
                or "No care guidance added yet."
            )

            if plant.get("personal_notes"):
                st.write("**Your notes**")
                st.write(plant["personal_notes"])

            if plant.get("image_source"):
                st.markdown(
                    f"[Image source and licence]({plant['image_source']})"
                )
            elif plant.get("image_credit"):
                st.caption(plant["image_credit"])

            if st.button(
            "Remove plant",
            key=f"{key_prefix}_remove_{plant['id']}",
        ):
                if workspace.get("active_sensor_plant_id")  == plant["id"]:
                    set_active_sensor_plant(workspace, None)

                delete_plant(workspace, plant["id"])
                persist()
                st.rerun()

# ---------- Sidebar ----------

st.sidebar.markdown(
    f"""
    <div style='font-family:Playfair Display,serif;
                font-size:21px;color:{PRIMARY};'>
        SMART GREENHOUSE
    </div>
    """,
    unsafe_allow_html=True,
)

st.sidebar.caption(
    profile.get("greenhouse_name")
    or "Personal plant-care workspace"
)

st.sidebar.divider()

pages = [
    "Overview",
    "My Plants",
    "Environment",
    "Growth Journal",
    "Research Library",
    "Profile & Settings",
]

if "workspace_navigation" not in st.session_state:
    st.session_state.workspace_navigation = "Overview"

page = st.sidebar.radio(
    "WORKSPACE",
    pages,
    label_visibility="visible",
    key="workspace_navigation",
)

st.sidebar.divider()
st.sidebar.caption("APPEARANCE")

theme_choice = st.sidebar.selectbox(
    "Theme",
    ["Auto", "Light", "Dark"],
    index=["Auto", "Light", "Dark"].index(
        st.session_state.theme_choice
    ),
)

if theme_choice != st.session_state.theme_choice:
    st.session_state.theme_choice = theme_choice
    st.rerun()

st.sidebar.caption(
    "Auto follows local time. Choose Light or Dark to override it."
)

st.sidebar.divider()

# ---------- Active soil sensor plant ----------

st.sidebar.markdown("### SOIL SENSOR ASSIGNMENT")

plant_options = [None] + [plant["id"] for plant in plants]

active_plant_id = workspace.get("active_sensor_plant_id")

# Handle a plant that was deleted while selected.
if active_plant_id not in plant_options:
    set_active_sensor_plant(workspace, None)
    persist()
    active_plant_id = None

plant_names = {
    plant["id"]: plant["name"]
    for plant in plants
}

selected_plant_id = st.sidebar.selectbox(
    "Currently measuring soil in",
    options=plant_options,
    index=plant_options.index(active_plant_id),
    format_func=lambda plant_id: (
        "No plant selected"
        if plant_id is None
        else plant_names.get(plant_id, "Unknown plant")
    ),
    key="sensor_plant_selector",
)

if selected_plant_id != workspace.get("active_sensor_plant_id"):
    set_active_sensor_plant(workspace, selected_plant_id)
    persist()

st.sidebar.caption(
    "Select the plant whose pot currently contains the soil moisture probe. "
    "Temperature, light and rain readings remain greenhouse-level."
)

st.sidebar.divider()

# ---------- Data connection and automatic inference ----------

st.sidebar.markdown("### DATA CONNECTION")
st.sidebar.caption(
    "Fetch the latest sensor entries from ThingSpeak "
    "and store them in your local database."
)

if st.sidebar.button(
    "Sync latest sensor data",
    use_container_width=True,
    key="sync_thingspeak_button",
):
    st.session_state.pop("sync_error", None)
    st.session_state.pop("ml_sync_error", None)

    try:
        with st.spinner("Fetching and processing sensor data..."):
            sync_result = run_sync(
            project_root=PROJECT_ROOT,
            results=100,
            assignment_history=workspace.get(
                "sensor_assignment_history",
                [],
            ),
            )

        st.session_state["last_sync_at"] = (
            datetime.now(ZoneInfo("Asia/Kolkata")).strftime(
                "%d %b %Y, %I:%M:%S %p IST"
            )
        )

        st.session_state["last_sync_summary"] = {
            "fetched": len(sync_result.raw_entries),
            "normalized": len(sync_result.records),
            "saved": sync_result.saved_count,
        }

        # Run the existing trained model on newly inserted records.
        # This does not retrain the model.
        new_entry_ids = getattr(
            sync_result,
            "new_entry_ids",
            (),
        )

        if new_entry_ids:
            try:
                with st.spinner(
                    "Evaluating new readings with the anomaly model..."
                ):
                    inference_result = run_anomaly_inference(
                        project_root=PROJECT_ROOT,
                        entry_ids=new_entry_ids,
                    )

                st.session_state["last_ml_sync_summary"] = (
                    inference_result
                )

            except Exception as ml_exc:
                # Keep the successful data sync even if inference fails.
                st.session_state["ml_sync_error"] = str(ml_exc)

        else:
            st.session_state["last_ml_sync_summary"] = {
                "requested": 0,
                "predicted": 0,
                "flagged": 0,
                "skipped": 0,
                "already_predicted": 0,
            }

        st.rerun()

    except Exception as exc:
        st.session_state["sync_error"] = str(exc)


if st.session_state.get("last_sync_summary"):
    sync_info = st.session_state["last_sync_summary"]

    st.sidebar.success("Last sync completed")

    st.sidebar.caption(
        f"Fetched: {sync_info['fetched']} | "
        f"Processed: {sync_info['normalized']} | "
        f"New records: {sync_info['saved']}"
    )

    st.sidebar.caption(
        "Last sync: "
        + st.session_state.get("last_sync_at", "Unknown")
    )

if st.session_state.get("last_ml_sync_summary") is not None:
    ml_info = st.session_state["last_ml_sync_summary"]

    st.sidebar.markdown("**Automatic anomaly inference**")

    if isinstance(ml_info, dict):
        st.sidebar.caption(
            f"Predicted: {ml_info.get('predicted', 0)} | "
            f"Flagged: {ml_info.get('flagged', 0)} | "
            f"Skipped: {ml_info.get('skipped', 0)}"
        )

        if ml_info.get("already_predicted", 0):
            st.sidebar.caption(
                f"Already evaluated: "
                f"{ml_info.get('already_predicted', 0)}"
            )
    else:
        st.sidebar.write(ml_info)

    st.sidebar.caption(
        "The existing model evaluates new eligible readings. "
        "It is not retrained during sync."
    )

if st.session_state.get("ml_sync_error"):
    st.sidebar.warning(
        "Sensor data synced, but anomaly inference failed: "
        + st.session_state["ml_sync_error"]
    )

if st.session_state.get("sync_error"):
    st.sidebar.error(
        "Sync failed: "
        + st.session_state["sync_error"]
    )

st.sidebar.divider()

st.sidebar.caption(
    "ESP32  /  ThingSpeak  /  Python  /  SQLite"
)


# ---------- Header ----------

display_name = (
    profile.get("name", "").strip()
    or "plant enthusiast"
)

workspace_name = (
    profile.get("greenhouse_name", "").strip()
    or "your growing space"
)


# ---------- Overview ----------

if page == "Overview":

    st.markdown(
        f"""
        <div class="hero">
          <div class="eyebrow">
            YOUR PERSONAL GROWING SPACE
          </div>
          <div class="hero-title">
            Hello, {safe_text(display_name)}.
          </div>
          <p class="hero-copy">
            Take a look at your plants and see what's happening
            in {safe_text(workspace_name)}.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        "<div class='section-kicker'>AT A GLANCE</div>",
        unsafe_allow_html=True,
    )

    st.subheader("Your growing space")

    metric_cols = st.columns(4, gap="small")

    metric_cols[0].metric(
        "Plants in collection",
        len(plants),
    )

    metric_cols[1].metric(
        "Indoor plants",
        sum(
            p.get("environment") == "Indoor"
            for p in plants
        ),
    )

    metric_cols[2].metric(
        "Outdoor plants",
        sum(
            p.get("environment") == "Outdoor"
            for p in plants
        ),
    )

    metric_cols[3].metric(
        "Growth observations",
        len(workspace["observations"]),
    )

    st.divider()

    left, right = st.columns(
        [1.45, 1],
        gap="large",
    )

    with left:
        st.markdown(
            "<div class='section-kicker'>YOUR COLLECTION</div>",
            unsafe_allow_html=True,
        )

        st.markdown(
            "<div class='topline'>",
            unsafe_allow_html=True,
        )

        st.subheader("Your plants")

        if st.button(
            "Manage collection",
            key="overview_manage",
        ):
            st.session_state.workspace_navigation = "My Plants"
            st.rerun()

        st.markdown("</div>", unsafe_allow_html=True)

        if not plants:
            st.info(
                "Your collection is ready. Add your first indoor "
                "or outdoor plant from My Plants."
            )

        else:
            cards = st.columns(
                min(2, len(plants)),
                gap="medium",
            )

            for index, plant in enumerate(plants[:4]):
                with cards[index % len(cards)]:
                    render_plant_card(
                        plant,
                        "overview",
                    )

    with right:
        st.markdown(
            "<div class='section-kicker'>CONNECTED ENVIRONMENT</div>",
            unsafe_allow_html=True,
        )

        st.subheader("Environment at a glance")

        if sensor_error:
            st.warning(
                f"Sensor database unavailable: {sensor_error}"
            )

        elif df.empty:
            st.info(
                "No stored sensor readings are available yet."
            )

        else:
            latest = df.iloc[-1]

            env_cols = st.columns(2)

            values = [
                (
                    "Temperature",
                    latest.get("temperature_c"),
                    " °C ",
                ),
                (
                    "Humidity",
                    latest.get("humidity_pct"),
                    "%",
                ),
                (
                    "Light sensor",
                    latest.get("light_raw"),
                    " ADC",
                ),
            ]

            for i, (label, value, unit) in enumerate(values):
                shown = (
                    "N/A"
                    if pd.isna(value)
                    else f"{value:.1f}{unit}"
                )

                env_cols[i % 2].metric(
                    label,
                    shown,
                )

            pump = latest.get("pump_state")

            st.caption(
                "Pump: "
                + (
                    "N/A"
                    if pd.isna(pump)
                    else ("ON" if pump == 1 else "OFF")
                )
                + " · Latest stored reading: "
                + latest["recorded_at"].strftime(
                    "%d %b %Y, %H:%M UTC"
                )
            )

            st.caption(
                "These are greenhouse-level readings, "
                "not individual measurements for each plant."
            )
            # Plant-specific soil moisture
            st.markdown("**Plant-specific soil moisture**")

            if selected_plant_id is None:
                st.info(
                "Select a plant in the sidebar to view its soil moisture readings."
                )

            elif "plant_id" not in df.columns:
                st.info(
                "Plant assignment data is not available in the database yet."
                )

            else:
                plant_records = df[
                    df["plant_id"] == selected_plant_id
                ].copy()

                plant_records["soil_moisture_pct"] = pd.to_numeric(
                    plant_records["soil_moisture_pct"],
                    errors="coerce",
                )

                plant_records = plant_records.dropna(
                subset=["soil_moisture_pct"]
                )

                if plant_records.empty:
                    st.info(
                        "No soil moisture readings have been assigned to "
                        f"{plant_names.get(selected_plant_id, 'this plant')} yet. "
                        "Select this plant before your next sensor sync."
                    )
                else:
                    latest_soil = plant_records.iloc[-1]

                    st.metric(
                        f"{plant_names.get(selected_plant_id, 'Selected plant')} "
                        "soil moisture",
                        f"{latest_soil['soil_moisture_pct']:.1f}%",
                    )

                    chart_data = plant_records[
                    ["recorded_at", "soil_moisture_pct"]
                    ].sort_values("recorded_at")

                    st.line_chart(
                    chart_data.set_index("recorded_at")[
                        "soil_moisture_pct"
                    ],
                    y_label="Soil moisture (%)",
                )

    st.divider()

    st.markdown(
        "<div class='section-kicker'>GROWTH JOURNAL</div>",
        unsafe_allow_html=True,
    )

    st.subheader("Recent observations")

    observations = sorted(
        workspace["observations"],
        key=lambda x: x.get("observed_on", ""),
        reverse=True,
    )

    if observations:
        names = {
            p["id"]: p["name"]
            for p in plants
        }

        recent = pd.DataFrame(observations[:5])

        recent["plant"] = (
            recent["plant_id"]
            .map(names)
            .fillna("Plant removed")
        )

        st.dataframe(
            recent[
                [
                    "observed_on",
                    "plant",
                    "height_cm",
                    "leaf_count",
                    "notes",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    else:
        st.caption(
            "Your journal is ready for its first real observation."
        )


# ---------- My Plants ----------

elif page == "My Plants":

    st.markdown(
        "<div class='section-kicker'>COLLECTION MANAGEMENT</div>",
        unsafe_allow_html=True,
    )

    st.title("My Plants")

    st.caption(
        "Build a personal catalogue of the plants you grow, "
        "indoors and outdoors."
    )

    add_tab, collection_tab = st.tabs(
        ["Discover & add", "My collection"]
    )

    with add_tab:

        st.subheader("Explore the starter catalogue")

        search = st.text_input(
            "Search plants",
            placeholder="Common or scientific name",
        )

        env_filter = st.selectbox(
            "Growing environment",
            [
                "All",
                "Indoor",
                "Outdoor",
                "Indoor / Outdoor",
            ],
        )

        filtered = [
            p
            for p in CATALOGUE
            if (
                search.lower() in p["name"].lower()
                or search.lower() in p["scientific_name"].lower()
            )
            and (
                env_filter == "All"
                or env_filter in p["environment"]
            )
        ]

        for plant in filtered:

            with st.container(border=True):

                col1, col2 = st.columns([4, 1])

                with col1:
                    st.markdown(f"**{plant['name']}**")
                    st.caption(
                        f"{plant['scientific_name']} · "
                        f"{plant['environment']}"
                    )
                    st.write(plant["description"])

                with col2:
                    if st.button(
                        "Add plant",
                        key=f"catalogue_add_{plant['name']}",
                    ):
                        exists = any(
                            p.get("scientific_name")
                            == plant["scientific_name"]
                            for p in plants
                        )

                        if exists:
                            st.warning(
                                "This plant is already in your collection."
                            )

                        else:
                            add_catalogue_plant(
                                workspace,
                                plant,
                            )

                            persist()

                            st.success(
                                "Plant added to your collection."
                            )

                            st.rerun()

        if not filtered:
            st.info(
                "No matching plants in the starter catalogue."
            )

        st.divider()

        st.subheader("Create a custom plant profile")

        with st.form("custom_plant_form"):

            custom_name = st.text_input("Plant name *")

            scientific_name = st.text_input(
                "Scientific name (optional)"
            )

            category = st.selectbox(
                "Category",
                [
                    "Indoor foliage",
                    "Flowering plant",
                    "Herb",
                    "Vegetable",
                    "Fruit",
                    "Tree",
                    "Other",
                ],
            )

            environment = st.selectbox(
                "Growing environment",
                [
                    "Indoor",
                    "Outdoor",
                    "Indoor / Outdoor",
                ],
            )

            care = st.text_area(
                "Care requirements and guidance"
            )

            notes = st.text_area(
                "Your personal notes"
            )

            uploaded_image = st.file_uploader(
                "Plant photograph (JPG, PNG or WEBP; max 5 MB)",
                type=["jpg", "jpeg", "png", "webp"],
            )

            submitted = st.form_submit_button(
                "Save custom plant"
            )

            if submitted:
                try:
                    add_custom_plant(
                        workspace,
                        DATA_DIR,
                        custom_name,
                        scientific_name,
                        category,
                        environment,
                        care,
                        notes,
                        uploaded_image,
                    )

                    persist()

                    st.success("Custom plant saved.")
                    st.rerun()

                except ValueError as exc:
                    st.error(str(exc))

    with collection_tab:

        if not plants:
            st.info("No plants added yet.")

        else:
            filter_value = st.selectbox(
                "Filter collection",
                [
                    "All",
                    "Indoor",
                    "Outdoor",
                    "Indoor / Outdoor",
                ],
            )

            visible = [
                p
                for p in plants
                if (
                    filter_value == "All"
                    or filter_value in p.get("environment", "")
                )
            ]

            cols = st.columns(3, gap="medium")

            for index, plant in enumerate(visible):
                with cols[index % 3]:
                    render_plant_card(
                        plant,
                        "collection",
                    )


# ---------- Environment ----------

elif page == "Environment":

    st.markdown(
        "<div class='section-kicker'>GREENHOUSE MONITORING</div>",
        unsafe_allow_html=True,
    )

    st.title("Environment")

    st.caption(
        "Explore historical readings collected by the connected ESP32 sensors."
    )

    if sensor_error:
        st.error(sensor_error)

    elif df.empty:
        st.info("No environmental records are available.")

    else:
        st.info(
            "These readings describe the monitored greenhouse "
            "environment. They are not plant-specific measurements."
        )

        # ---------- Environmental assessment ----------

        st.divider()

        st.markdown(
            "<div class='section-kicker'>ENVIRONMENTAL INTELLIGENCE</div>",
            unsafe_allow_html=True,
        )

        st.subheader("Current environmental assessment")

        st.caption(
            "A transparent assessment of the latest stored greenhouse "
            "readings. No plant-specific thresholds have been assumed."
        )

        latest = df.iloc[-1]

        readings = {
            "soil_moisture_pct": latest.get("soil_moisture_pct"),
            "temperature_c": latest.get("temperature_c"),
            "humidity_pct": latest.get("humidity_pct"),
            "light_raw": latest.get("light_raw"),
            "rain_status": latest.get("rain_status"),
            "pump_state": latest.get("pump_state"),
        }

        try:
            assessment = assess_environment(
                readings,
                thresholds={},
            )

            status_labels = {
                "missing_or_invalid": "Missing / invalid",
                "sensor_value_out_of_bounds": "Out of sensor range",
                "range_not_configured": "Target range not configured",
                "rain_detected": "Rain detected",
                "no_rain_detected": "No rain detected",
                "pump_on": "Pump ON",
                "pump_off": "Pump OFF",
                "invalid_binary_value": "Invalid binary reading",
            }

            display_names = {
                "soil_moisture_pct": "Soil moisture",
                "temperature_c": "Temperature",
                "humidity_pct": "Humidity",
                "light_raw": "Light sensor",
                "rain_status": "Rain sensor",
                "pump_state": "Water pump",
            }

            result_rows = []

            for feature, result in assessment["features"].items():
                value = result.get("value")

                if value is None:
                    displayed_value = "N/A"
                elif feature == "temperature_c":
                    displayed_value = f"{value:.1f} °C"
                elif feature in ("soil_moisture_pct", "humidity_pct"):
                    displayed_value = f"{value:.1f}%"
                elif feature == "light_raw":
                    displayed_value = f"{value:.0f} ADC"
                else:
                    displayed_value = str(value)

                result_rows.append({
                    "Parameter": display_names[feature],
                    "Latest reading": displayed_value,
                    "Assessment": status_labels.get(
                        result["status"],
                        result["status"].replace("_", " ").title(),
                    ),
                    "Interpretation": result["message"],
                })

            overall = assessment["overall_status"]

            if overall == "insufficient_configuration":
                st.info(
                    "Target ranges are not configured. The system can "
                    "validate sensor readings, but cannot determine whether "
                    "conditions are suitable for a particular plant."
                )
            elif overall == "needs_attention":
                st.warning("One or more configured parameters need attention.")
            elif overall == "incomplete_data":
                st.warning("Some environmental readings are unavailable.")
            else:
                st.success("Configured environmental ranges are satisfied.")

            st.dataframe(
                pd.DataFrame(result_rows),
                use_container_width=True,
                hide_index=True,
            )

            st.caption(
                "Assessment method: configurable rule-based validation. "
                "This is not a confirmed plant-health diagnosis or a "
                "growth prediction."
            )

        except (ValueError, TypeError, KeyError) as exc:
            st.error(f"Environmental assessment could not be completed: {exc}")

        # ---------- ML anomaly monitor ----------

        st.divider()

        st.markdown(
            "<div class='section-kicker'>MACHINE LEARNING</div>",
            unsafe_allow_html=True,
        )

        st.subheader("Environmental anomaly monitor")

        st.caption(
            "Exploratory anomaly detection using Isolation Forest "
            "and an IQR statistical baseline."
        )

        ml_dir = PROJECT_ROOT / "data" / "ml"
        predictions_path = ml_dir / "anomaly_predictions.csv"
        report_path = ml_dir / "anomaly_experiment_report.json"

        if not predictions_path.exists() or not report_path.exists():
            st.info(
                "Anomaly experiment files are unavailable. "
                "Run the anomaly detection experiment first."
            )
        else:
            try:
                anomaly_df = pd.read_csv(predictions_path)

                with open(report_path, "r", encoding="utf-8") as file:
                    anomaly_report = json.load(file)

                if anomaly_df.empty:
                    st.info("No anomaly predictions are available.")
                else:
                    isolation_flags = anomaly_df[
                        anomaly_df["isolation_forest_anomaly"] == True
                    ]

                    iqr_flags = anomaly_df[
                        anomaly_df["iqr_baseline_anomaly"] == True
                    ]

                    common_flags = anomaly_df[
                        (anomaly_df["isolation_forest_anomaly"] == True)
                        & (anomaly_df["iqr_baseline_anomaly"] == True)
                    ]

                    m1, m2, m3, m4 = st.columns(4)

                    m1.metric(
                        "Observations analysed",
                        len(anomaly_df),
                    )

                    m2.metric(
                        "Isolation Forest",
                        len(isolation_flags),
                    )

                    m3.metric(
                        "IQR baseline",
                        len(iqr_flags),
                    )

                    m4.metric(
                        "Both methods",
                        len(common_flags),
                    )

                    st.info(
                        "These are unusual readings relative to this "
                        "small historical dataset. They are not confirmed "
                        "sensor failures or plant-health diagnoses."
                    )

                    st.markdown("#### Flagged observations")

                    flagged_df = anomaly_df[
                        (anomaly_df["isolation_forest_anomaly"] == True)
                        | (anomaly_df["iqr_baseline_anomaly"] == True)
                    ].copy()

                    if flagged_df.empty:
                        st.success("No observations were flagged.")
                    else:
                        flagged_df["Detection method"] = flagged_df.apply(
                            lambda row: (
                                "Both methods"
                                if row["isolation_forest_anomaly"]
                                and row["iqr_baseline_anomaly"]
                                else "Isolation Forest"
                                if row["isolation_forest_anomaly"]
                                else "IQR baseline"
                            ),
                            axis=1,
                        )

                        display_columns = [
                            "entry_id",
                            "recorded_at",
                            "soil_moisture_pct",
                            "temperature_c",
                            "humidity_pct",
                            "light_raw",
                            "Detection method",
                        ]

                        st.dataframe(
                            flagged_df[display_columns].sort_values(
                                "recorded_at",
                                ascending=False,
                            ),
                            use_container_width=True,
                            hide_index=True,
                        )

                    with st.expander("Experiment configuration and limitations"):
                        config = anomaly_report.get(
                            "model_configuration", {}
                        )

                        st.write(
                            f"Algorithm: "
                            f"{anomaly_report.get('algorithm', 'N/A')}"
                        )

                        st.write(
                            f"Training observations: "
                            f"{anomaly_report.get('training_observations', 0)}"
                        )

                        st.write(
                            f"Contamination setting: "
                            f"{config.get('contamination', 'N/A')}"
                        )

                        st.write(
                            f"Random state: "
                            f"{config.get('random_state', 'N/A')}"
                        )

                        st.markdown("**Known limitations**")

                        for limitation in anomaly_report.get(
                            "limitations", []
                        ):
                            st.write(f"- {limitation}")

                        st.caption(
                            "No ground-truth anomaly labels are available. "
                            "The experiment has not established predictive "
                            "accuracy or deployment readiness."
                        )

            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
            ) as exc:
                st.error(
                    f"Anomaly monitor could not be loaded: {exc}"
                )

        # ---------- Historical sensor chart ----------

        options = {
            "Soil moisture (%)": "soil_moisture_pct",
            "Temperature (°C)": "temperature_c",
            "Humidity (%)": "humidity_pct",
            "Light sensor (raw ADC)": "light_raw",
        }

        selected = st.selectbox(
            "Choose a parameter",
            list(options.keys()),
        )

        field = options[selected]

        chart_data = df[
            ["recorded_at", field]
        ].dropna()

        if not chart_data.empty:

            fig = px.line(
                chart_data,
                x="recorded_at",
                y=field,
                markers=True,
                title=selected,
            )

            fig.update_traces(
                line=dict(
                    color=PRIMARY,
                    width=2.5,
                ),
                marker=dict(
                    color=ACCENT,
                    size=5,
                ),
            )

            fig.update_layout(
                paper_bgcolor=PLOT_BG,
                plot_bgcolor=PLOT_BG,
                font_color=TEXT,
                xaxis_title="Recorded time (UTC)",
                yaxis_title=selected,
                margin=dict(
                    l=20,
                    r=20,
                    t=55,
                    b=20,
                ),
                xaxis=dict(showgrid=False),
                yaxis=dict(gridcolor=BORDER),
            )

            st.plotly_chart(
                fig,
                use_container_width=True,
            )

        col1, col2 = st.columns(
            [1, 1],
            gap="large",
        )

        with col1:

            st.subheader("Pump activity")

            pump_counts = (
                df["pump_state"]
                .map({0: "OFF", 1: "ON"})
                .value_counts()
                .reset_index()
            )

            pump_counts.columns = [
                "Pump state",
                "Records",
            ]

            if not pump_counts.empty:

                pie = px.pie(
                    pump_counts,
                    names="Pump state",
                    values="Records",
                    hole=0.62,
                )

                pie.update_layout(
                    paper_bgcolor=PLOT_BG,
                    font_color=TEXT,
                    margin=dict(
                        l=10,
                        r=10,
                        t=20,
                        b=10,
                    ),
                )

                st.plotly_chart(
                    pie,
                    use_container_width=True,
                )

        with col2:

            st.subheader("Data quality")

            q1, q2, q3 = st.columns(3)

            q1.metric(
                "Stored",
                summary.get("record_count", 0),
            )

            q2.metric(
                "Valid",
                summary.get("valid_record_count", 0),
            )

            q3.metric(
                "Incomplete",
                summary.get("incomplete_record_count", 0),
            )

            warnings = find_suspicious_readings(records)

            if warnings:
                st.warning(
                    f"{len(warnings)} zero temperature or humidity "
                    "readings need verification."
                )

                st.dataframe(
                    pd.DataFrame(warnings),
                    use_container_width=True,
                    hide_index=True,
                )

        with st.expander("View stored sensor records"):

            display_columns = [
                "entry_id",
                "recorded_at",
                "soil_moisture_pct",
                "temperature_c",
                "humidity_pct",
                "light_raw",
                "rain_status",
                "pump_state",
            ]

            st.dataframe(
                df[display_columns].sort_values(
                    "recorded_at",
                    ascending=False,
                ),
                use_container_width=True,
                hide_index=True,
            )


# ---------- Growth Journal ----------

elif page == "Growth Journal":

    st.markdown(
        "<div class='section-kicker'>OBSERVATIONS & PROGRESS</div>",
        unsafe_allow_html=True,
    )

    st.title("Growth Journal")

    st.caption(
        "Record actual measurements over time. "
        "These observations can support future model development."
    )

    if not plants:
        st.info(
            "Add a plant before recording growth observations."
        )

    else:
        plant_options = {
            p["name"]: p["id"]
            for p in plants
        }

        with st.form("growth_observation_form"):

            selected_name = st.selectbox(
                "Plant",
                list(plant_options.keys()),
            )

            observed_on = st.date_input(
                "Observation date",
                value=date.today(),
            )

            height = st.number_input(
                "Height in centimetres (leave 0 if not measured)",
                min_value=0.0,
                max_value=10000.0,
                value=0.0,
                step=0.5,
            )

            leaves = st.number_input(
                "Leaf count (leave 0 if not counted)",
                min_value=0,
                max_value=100000,
                value=0,
                step=1,
            )

            notes = st.text_area(
                "Observation notes"
            )

            save_observation = st.form_submit_button(
                "Save observation"
            )

            if save_observation:
                add_observation(
                    workspace,
                    plant_options[selected_name],
                    observed_on.isoformat(),
                    height if height > 0 else None,
                    int(leaves) if leaves > 0 else None,
                    notes,
                )

                persist()

                st.success("Observation saved.")
                st.rerun()

    if workspace["observations"]:

        st.divider()
        st.subheader("Observation history")

        names = {
            p["id"]: p["name"]
            for p in plants
        }

        observation_df = pd.DataFrame(
            workspace["observations"]
        )

        observation_df["plant"] = (
            observation_df["plant_id"]
            .map(names)
            .fillna("Plant removed")
        )

        st.dataframe(
            observation_df[
                [
                    "observed_on",
                    "plant",
                    "height_cm",
                    "leaf_count",
                    "notes",
                ]
            ].sort_values(
                "observed_on",
                ascending=False,
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.caption(
        "Growth predictions are not enabled yet. "
        "The journal stores real observations rather than generated progress."
    )


# ---------- Research Library ----------

elif page == "Research Library":

    st.markdown(
        "<div class='section-kicker'>REFERENCE DESK</div>",
        unsafe_allow_html=True,
    )

    st.title("Research Library")

    st.caption(
        "External references for plant identification, "
        "taxonomy and cultivation guidance."
    )

    resources = [
        (
            "Royal Botanic Gardens, Kew",
            "Plant taxonomy, accepted scientific names and botanical information.",
            "https://powo.science.kew.org/",
        ),
        (
            "Royal Horticultural Society",
            "Plant profiles and horticultural advice.",
            "https://www.rhs.org.uk/plants",
        ),
        (
            "Tamil Nadu Agricultural University",
            "Agricultural and horticultural crop production resources.",
            "https://agritech.tnau.ac.in/",
        ),
        (
            "ICAR",
            "Indian agricultural research and crop-related resources.",
            "https://icar.org.in/",
        ),
        (
            "Wikimedia Commons",
            "Photographs and illustrations with individual reuse licences.",
            "https://commons.wikimedia.org/",
        ),
    ]

    for name, description, url in resources:

        with st.container(border=True):

            st.markdown(f"**{name}**")
            st.write(description)
            st.markdown(f"[Visit source]({url})")

    st.caption(
        "Catalogue descriptions are introductory guidance, not universal "
        "growing prescriptions. Requirements vary by cultivar, climate "
        "and growing conditions."
    )


# ---------- Profile & Settings ----------

elif page == "Profile & Settings":

    st.markdown(
        "<div class='section-kicker'>YOUR WORKSPACE</div>",
        unsafe_allow_html=True,
    )

    st.title("Profile & Settings")

    st.caption(
        "Personalise the plant-care workspace."
    )

    with st.form("profile_form"):

        name = st.text_input(
            "Your name",
            value=profile.get("name", ""),
        )

        greenhouse_name = st.text_input(
            "Workspace name",
            value=profile.get("greenhouse_name", "My Greenhouse"),
        )

        location = st.text_input(
            "City or growing location",
            value=profile.get("location", ""),
        )

        save_profile = st.form_submit_button(
            "Save profile"
        )

        if save_profile:

            workspace["profile"] = {
                "name": name.strip(),
                "greenhouse_name": greenhouse_name.strip(),
                "location": location.strip(),
            }

            persist()

            st.success("Profile saved.")
            st.rerun()

    st.divider()

    st.subheader("Workspace information")

    st.write(
        f"Plants in collection: {len(plants)}"
    )

    st.write(
        f"Growth observations: {len(workspace['observations'])}"
    )

    st.caption(
        f"Local data directory: {DATA_DIR}"
    )

    st.caption(
        "This is a local single-user prototype. "
        "Profile and plant records are stored on this computer; "
        "authentication and cloud synchronisation are not enabled."
    )


# ---------- Footer ----------

st.divider()

st.caption(
    "SMART GREENHOUSE AI  ·  "
    "Personal Plant Care & Environmental Intelligence"
)