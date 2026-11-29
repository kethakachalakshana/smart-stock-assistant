import io
import math
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.cleaner import clean_sales_data, load_sales_file
from src.forecaster import forecast_all_products
from src.recommender import generate_recommendations

st.set_page_config(
    page_title="Smart Sales & Stock Assistant",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Custom CSS ---
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+Sinhala:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', 'Noto Sans Sinhala', sans-serif !important;
    }
    .block-container { padding-top: 1.5rem; padding-bottom: 2.5rem; }

    .hero-banner {
        background: linear-gradient(135deg, #1E1B4B 0%, #0F172A 55%, #064E3B 100%);
        border: 1px solid rgba(99, 102, 241, 0.35);
        border-radius: 16px;
        padding: 1.6rem 2rem;
        margin-bottom: 1.5rem;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
    }
    .hero-badge {
        display: inline-block;
        background: rgba(99, 102, 241, 0.22);
        color: #A5B4FC;
        border: 1px solid rgba(129, 140, 248, 0.4);
        border-radius: 999px;
        padding: 0.2rem 0.75rem;
        font-size: 0.78rem;
        font-weight: 600;
        margin-bottom: 0.6rem;
    }
    .hero-title { font-size: 2rem; font-weight: 700; color: #F8FAFC; margin: 0 0 0.35rem 0; }
    .hero-subtitle { font-size: 0.96rem; color: #CBD5E1; margin: 0; line-height: 1.5; }

    .kpi-card {
        background: linear-gradient(180deg, #1E293B 0%, #0F172A 100%);
        border: 1px solid rgba(148, 163, 184, 0.16);
        border-radius: 14px;
        padding: 1.15rem 1.25rem;
        transition: transform 0.2s ease, border-color 0.2s ease;
        height: 100%;
    }
    .kpi-card:hover {
        transform: translateY(-3px);
        border-color: rgba(99, 102, 241, 0.55);
        box-shadow: 0 8px 22px rgba(0, 0, 0, 0.35);
    }
    .kpi-red { border-left: 4px solid #EF4444; }
    .kpi-blue { border-left: 4px solid #3B82F6; }
    .kpi-emerald { border-left: 4px solid #10B981; }
    .kpi-amber { border-left: 4px solid #F59E0B; }

    .kpi-label { font-size: 0.82rem; color: #94A3B8; font-weight: 500; margin-bottom: 0.4rem; }
    .kpi-value { font-size: 1.75rem; font-weight: 700; color: #F8FAFC; line-height: 1.2; }
    .kpi-sub { font-size: 0.76rem; color: #64748B; margin-top: 0.35rem; }

    .alert-card {
        background: rgba(30, 41, 59, 0.65);
        border: 1px solid rgba(148, 163, 184, 0.16);
        border-radius: 12px;
        padding: 0.95rem 1.15rem;
        margin-bottom: 0.75rem;
    }
    .alert-urgent { border-left: 4px solid #EF4444; background: rgba(239, 68, 68, 0.08); }
    .alert-overstock { border-left: 4px solid #F59E0B; background: rgba(245, 158, 11, 0.08); }
    .alert-title { font-size: 0.98rem; font-weight: 700; color: #F8FAFC; margin-bottom: 0.25rem; }
    .alert-action { font-size: 0.86rem; font-weight: 600; margin-bottom: 0.3rem; }
    .alert-reason { font-size: 0.83rem; color: #CBD5E1; line-height: 1.45; }

    .stTabs [data-baseweb="tab-list"] {
        gap: 8px; background-color: #111827; padding: 6px;
        border-radius: 12px; border: 1px solid rgba(148, 163, 184, 0.14);
    }
    .stTabs [data-baseweb="tab"] { border-radius: 8px; padding: 8px 18px; font-weight: 600; }
    .stTabs [aria-selected="true"] { background-color: #6366F1 !important; color: #FFFFFF !important; }
    section[data-testid="stSidebar"] { border-right: 1px solid rgba(148, 163, 184, 0.12); }
    </style>
    """,
    unsafe_allow_html=True,
)

TEXT = {
    "English": {
        "badge": "AI-POWERED RETAIL FORECASTING • BIG DATA READY",
        "title": "📦 Smart Sales & Stock Assistant",
        "subtitle": "Upload any small shop or large POS/Kaggle sales dataset (500k+ rows supported) for parallel AI forecasting, reorder quantities, and plain-language explanations.",
        "sidebar_header": "⚙️ Data & Forecast Controls",
        "upload_label": "Upload Sales File (.xlsx or .csv)",
        "use_demo": "Use Sri Lankan Demo Shop Data",
        "download_template": "📥 Blank Excel Template",
        "col_map_header": "🔗 Match Your Excel/CSV Columns",
        "top_n_label": "Top Best-Selling Products to Forecast",
        "forecast_days": "Forecast Horizon (Days)",
        "safety_stock": "Safety Stock Buffer (%)",
        "eval_acc": "Calculate Model Accuracy (WAPE)",
        "kpi_urgent": "Urgent Reorders",
        "kpi_urgent_sub": "Stock runs out within 10 days",
        "kpi_units": "Total Units Needed",
        "kpi_units_sub": "Across analyzed products",
        "kpi_budget": "Est. Order Budget",
        "kpi_budget_sub": "Based on unit prices (if provided)",
        "kpi_overstock": "Overstocked Items",
        "kpi_overstock_sub": "Excess capital tied up in stock",
        "tab_action": "📋 Action Plan & Overview",
        "tab_charts": "📈 Forecast & What-If Simulator",
        "tab_audit": "🧹 Data Cleaning Report",
        "alerts_header": "🚨 Priority Attention Needed",
        "charts_overview": "📊 Visual Demand & Budget Overview (Top 15)",
        "table_header": "📑 Complete Inventory Action Table",
        "search_placeholder": "🔍 Search product name...",
        "filter_label": "Filter by status:",
        "download_po": "📥 Download Purchase Order (Excel)",
        "select_prod": "Select a product to inspect:",
        "sim_slider": "Simulate Demand Change (Festival / Promo %)",
        "clean_msg": "Auto-cleaned your dataset before forecasting — zero manual Excel editing needed!",
        "no_data_info": "👈 Upload any sales Excel/CSV file from the sidebar or enable **Use Sri Lankan Demo Shop Data** to start.",
    },
    "සිංහල": {
        "badge": "AI තාක්ෂණයෙන් බලගැන්වූ තොග පාලන සහායක • BIG DATA READY",
        "title": "📦 Smart Sales & Stock Assistant",
        "subtitle": "කුඩා කඩේක හෝ ලොකු POS/Kaggle විකුණුම් දත්ත (Rows 500,000+ පවා) upload කර, සමාන්තර AI අනාවැකි, නිවැරදි Order ප්‍රමාණ සහ පැහැදිලි කිරීම් ලබාගන්න.",
        "sidebar_header": "⚙️ දත්ත සහ සැකසුම්",
        "upload_label": "විකුණුම් File එක Upload කරන්න (.xlsx / .csv)",
        "use_demo": "ලංකාවේ Demo කඩේ දත්ත පාවිච්චි කරන්න",
        "download_template": "📥 හිස් Excel Template එක ගන්න",
        "col_map_header": "🔗 ඔබේ Excel/CSV Columns ගලපන්න",
        "top_n_label": "වැඩියෙන්ම විකිණෙන භාණ්ඩ කීයක් Forecast කරන්නද?",
        "forecast_days": "අනාවැකි කාලසීමාව (දින ගණන)",
        "safety_stock": "ආරක්ෂිත තොගය / Safety Stock (%)",
        "eval_acc": "Model නිරවද්‍යතාවය (WAPE) ගණනය කරන්න",
        "kpi_urgent": "වහාම Order කළ යුතු භාණ්ඩ",
        "kpi_urgent_sub": "දින 10ක් ඇතුළත තොග අවසන් වන භාණ්ඩ",
        "kpi_units": "මුළු අවශ්‍ය Units ගණන",
        "kpi_units_sub": "විශ්ලේෂණය කළ සියලුම භාණ්ඩ සඳහා",
        "kpi_budget": "ඇස්තමේන්තුගත වියදම",
        "kpi_budget_sub": "ඒකක මිල ගණන් ලබා දී ඇත්නම්",
        "kpi_overstock": "තොග වැඩි භාණ්ඩ (Overstock)",
        "kpi_overstock_sub": "අනවශ්‍ය ලෙස මුදල් හිරවී ඇති භාණ්ඩ",
        "tab_action": "📋 ක්‍රියාමාර්ග සහ සාරාංශය",
        "tab_charts": "📈 අනාවැකි සහ What-If Simulator",
        "tab_audit": "🧹 දත්ත පිරිසිදු කිරීමේ වාර්තාව",
        "alerts_header": "🚨 වහාම අවධානය යොමු කළ යුතු භාණ්ඩ",
        "charts_overview": "📊 තොග සහ වියදම් දෘශ්‍ය සාරාංශය (Top 15)",
        "table_header": "📑 සම්පූර්ණ තොග ක්‍රියාමාර්ග වගුව",
        "search_placeholder": "🔍 භාණ්ඩයේ නම සොයන්න...",
        "filter_label": "තත්ත්වය අනුව පෙරන්න:",
        "download_po": "📥 Purchase Order ලැයිස්තුව Download කරන්න (Excel)",
        "select_prod": "විස්තර සහ ප්‍රස්තාරය බැලීමට භාණ්ඩයක් තෝරන්න:",
        "sim_slider": "ඉල්ලුම වෙනස් වුවහොත් බලන්න (උත්සව / ප්‍රවර්ධන %)",
        "clean_msg": "අනාවැකි සෑදීමට පෙර ඔබේ දත්ත වල තිබූ දෝෂ ස්වයංක්‍රීයව නිවැරදි කළා!",
        "no_data_info": "👈 ආරම්භ කිරීමට වම් පැත්තේ sidebar එකෙන් ඕනෑම Excel/CSV file එකක් upload කරන්න හෝ **Demo කඩේ දත්ත** තෝරන්න.",
    },
}


def _guess_column_index(columns: list[str], keywords: list[str], default_idx: int = 0) -> int:
    for idx, col in enumerate(columns):
        if any(k in col.lower() for k in keywords):
            return idx
    return min(default_idx, len(columns) - 1)


def _guess_optional_index(columns: list[str], keywords: list[str]) -> int:
    for idx, col in enumerate(columns):
        if any(k in col.lower() for k in keywords):
            return idx + 1
    return 0


def _df_to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Sheet1") -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return buffer.getvalue()


def _create_blank_template() -> bytes:
    sample = pd.DataFrame([
        {"Sale Date": "2026-10-01", "Item Name": "Sunlight Soap 100g", "Qty Sold": 12, "Current Stock": 80, "Unit Price (LKR)": 160},
        {"Sale Date": "2026-10-02", "Item Name": "Munchee Cream Cracker", "Qty Sold": 9, "Current Stock": 45, "Unit Price (LKR)": 320},
    ])
    return _df_to_excel_bytes(sample, sheet_name="Sales_Template")


def _kpi_card_html(label: str, value: str, sub: str, accent: str) -> str:
    return f"""
    <div class="kpi-card kpi-{accent}">
        <div class="kpi-label">{label}</div>
        <div class="kpi-value">{value}</div>
        <div class="kpi-sub">{sub}</div>
    </div>
    """


@st.cache_data(show_spinner=False)
def load_cached_file(file_bytes: bytes, file_name: str) -> pd.DataFrame:
    """ලොකු CSV/Excel file එකක් එකපාරක් කියවලා memory එකේ cache කරනවා."""
    buf = io.BytesIO(file_bytes)
    buf.name = file_name
    return load_sales_file(buf)


@st.cache_data(show_spinner=False)
def run_cached_pipeline(
    raw_df: pd.DataFrame,
    column_map: dict,
    top_n_products: int | None,
    forecast_days: int,
    evaluate_accuracy: bool,
):
    """Data Cleaning සහ Parallel Prophet Forecasting ප්‍රතිඵල cache කරනවා."""
    daily_df, meta_df, audit_report = clean_sales_data(
        raw_df, column_map=column_map, top_n_products=top_n_products
    )
    forecasts = forecast_all_products(
        daily_df,
        forecast_days=forecast_days,
        evaluate_accuracy=evaluate_accuracy,
        max_workers=2,
    )
    return daily_df, meta_df, audit_report, forecasts


def build_stock_vs_demand_chart(rec_df: pd.DataFrame, forecast_days: int, lang: str, has_stock: bool) -> go.Figure:
    top_chart_df = rec_df.nlargest(15, "predicted_sales")
    fig = go.Figure()
    if has_stock:
        fig.add_trace(go.Bar(
            name="Current Stock" if lang == "English" else "දැනට Stock",
            x=top_chart_df["product"],
            y=top_chart_df["current_stock"],
            marker_color="#38BDF8",
        ))
    fig.add_trace(go.Bar(
        name=f"Next {forecast_days}d Demand" if lang == "English" else f"ඉදිරි දින {forecast_days} ඉල්ලුම",
        x=top_chart_df["product"],
        y=top_chart_df["predicted_sales"],
        marker_color="#818CF8",
    ))
    title_en = "Current Stock vs. Predicted Demand" if has_stock else f"Top Products — Next {forecast_days}d Predicted Demand"
    title_si = "දැනට ඇති තොගය vs. අපේක්ෂිත ඉල්ලුම" if has_stock else f"ඉදිරි දින {forecast_days} අපේක්ෂිත ඉල්ලුම"
    fig.update_layout(
        barmode="group",
        title=title_en if lang == "English" else title_si,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(15,23,42,0.45)",
        font=dict(color="#E2E8F0"),
        height=370,
        margin=dict(l=10, r=10, t=50, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(gridcolor="rgba(148,163,184,0.12)"),
    )
    return fig


def build_budget_donut_chart(rec_df: pd.DataFrame, lang: str) -> go.Figure:
    order_df = rec_df[rec_df["est_order_cost_lkr"] > 0].nlargest(10, "est_order_cost_lkr")
    fig = go.Figure()
    if order_df.empty:
        fig.add_annotation(
            text="No Unit Price / Budget Data",
            showarrow=False,
            font=dict(size=14, color="#94A3B8"),
        )
    else:
        fig.add_trace(go.Pie(
            labels=order_df["product"],
            values=order_df["est_order_cost_lkr"],
            hole=0.58,
            marker=dict(colors=["#6366F1", "#10B981", "#F59E0B", "#EC4899", "#38BDF8", "#A855F7", "#14B8A6", "#F97316"]),
            textinfo="percent",
            hovertemplate="<b>%{label}</b><br>%{value:,.0f} (%{percent})<extra></extra>",
        ))
    fig.update_layout(
        title="Top Reorder Budget Share" if lang == "English" else "Order වියදම බෙදී යන ආකාරය",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#E2E8F0"),
        height=370,
        margin=dict(l=10, r=10, t=50, b=20),
        legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5),
    )
    return fig


def build_forecast_chart(product_name: str, fc_result: dict, lang: str, demand_shift_pct: int = 0) -> go.Figure:
    chart_df = fc_result["forecast_df"]
    fig = go.Figure()

    if fc_result["status"] == "insufficient_data":
        fig.add_trace(go.Bar(
            x=chart_df["ds"], y=chart_df["actual"],
            name="Actual Sales" if lang == "English" else "සැබෑ විකුණුම්",
            marker_color="#38BDF8",
        ))
        fig.update_layout(
            title=f"{product_name} — Recent Sales",
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(15,23,42,0.45)",
            font=dict(color="#E2E8F0"), height=410,
        )
        return fig

    last_actual_date = chart_df.loc[chart_df["actual"].notna(), "ds"].max()
    display_start = last_actual_date - pd.Timedelta(days=120)
    plot_df = chart_df[chart_df["ds"] >= display_start].copy()

    past_part = plot_df[plot_df["ds"] <= last_actual_date]
    future_part = plot_df[plot_df["ds"] > last_actual_date].copy()

    multiplier = 1.0 + (demand_shift_pct / 100.0)
    sim_yhat = future_part["yhat"] * multiplier
    sim_upper = future_part["yhat_upper"] * multiplier
    sim_lower = future_part["yhat_lower"] * multiplier

    fig.add_trace(go.Scatter(
        x=pd.concat([future_part["ds"], future_part["ds"][::-1]]),
        y=pd.concat([sim_upper, sim_lower[::-1]]),
        fill="toself", fillcolor="rgba(244, 63, 94, 0.16)",
        line=dict(color="rgba(255,255,255,0)"), hoverinfo="skip",
        name="Forecast Range" if lang == "English" else "අනාවැකි පරාසය",
    ))
    fig.add_trace(go.Scatter(
        x=past_part["ds"], y=past_part["actual"], mode="lines+markers",
        name="Actual Sales" if lang == "English" else "සැබෑ විකුණුම්",
        line=dict(color="#38BDF8", width=2.2), marker=dict(size=4.5),
    ))
    fc_label = "AI Forecast" if lang == "English" else "AI අනාවැකිය"
    if demand_shift_pct != 0:
        fc_label += f" ({demand_shift_pct:+d}%)"
    fig.add_trace(go.Scatter(
        x=future_part["ds"], y=sim_yhat, mode="lines",
        name=fc_label, line=dict(color="#F43F5E", width=3, dash="dash"),
    ))
    fig.add_vline(x=last_actual_date, line_width=1.5, line_dash="dot", line_color="#94A3B8")

    fig.update_layout(
        title=f"{product_name} — Sales History & AI Forecast",
        xaxis_title="Date" if lang == "English" else "දිනය",
        yaxis_title="Daily Units" if lang == "English" else "දෛනික විකුණුම් (Units)",
        hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(15,23,42,0.45)",
        font=dict(color="#E2E8F0"), height=430,
        margin=dict(l=10, r=10, t=55, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(gridcolor="rgba(148,163,184,0.12)"),
        xaxis=dict(gridcolor="rgba(148,163,184,0.08)"),
    )
    return fig


# --- Sidebar UI ---
with st.sidebar:
    lang = st.radio("🌐 Language / භාෂාව", ["English", "සිංහල"], horizontal=True)
    t = TEXT[lang]

    st.markdown(f"### {t['sidebar_header']}")

    demo_path = Path(__file__).resolve().parent / "data" / "lanka_shop_messy_sales.xlsx"
    use_demo = st.toggle(t["use_demo"], value=demo_path.exists())
    uploaded_file = st.file_uploader(t["upload_label"], type=["xlsx", "xls", "csv"])

    st.download_button(
        label=t["download_template"],
        data=_create_blank_template(),
        file_name="shop_sales_template.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

    st.divider()
    top_n_choice = st.selectbox(t["top_n_label"], [10, 15, 25, 50, "All (Slow for >50)"], index=1)
    top_n_products = None if isinstance(top_n_choice, str) else int(top_n_choice)

    forecast_days = st.select_slider(t["forecast_days"], options=[30, 60, 90], value=30)
    safety_stock_pct = st.slider(t["safety_stock"], min_value=0, max_value=40, value=15, step=5)
    evaluate_accuracy = st.toggle(t["eval_acc"], value=False)

# --- Hero Banner ---
st.markdown(
    f"""
    <div class="hero-banner">
        <div class="hero-badge">{t['badge']}</div>
        <div class="hero-title">{t['title']}</div>
        <div class="hero-subtitle">{t['subtitle']}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- Load Raw Data ---
raw_df = None
if uploaded_file is not None:
    try:
        with st.spinner(f"Reading `{uploaded_file.name}`..."):
            raw_df = load_cached_file(uploaded_file.getvalue(), uploaded_file.name)
    except Exception as e:
        st.error(f"Error reading uploaded file: {e}")
elif use_demo and demo_path.exists():
    raw_df = load_cached_file(demo_path.read_bytes(), demo_path.name)

if raw_df is None:
    st.info(t["no_data_info"])
    st.stop()

# --- Column Mapping (Stock & Price are Optional) ---
cols = list(raw_df.columns)
with st.sidebar:
    with st.expander(t["col_map_header"], expanded=(uploaded_file is not None)):
        col_date = st.selectbox("Date Column *", cols, index=_guess_column_index(cols, ["date", "day", "time", "invoice"], 0))
        col_prod = st.selectbox("Product / Item Column *", cols, index=_guess_column_index(cols, ["item", "product", "desc", "sub-category", "sku", "name"], 1))
        col_qty = st.selectbox("Quantity / Sales Column *", cols, index=_guess_column_index(cols, ["qty", "quantity", "sales", "sold", "units"], 2))

        stock_options = ["(None - Forecast Only)"] + cols
        col_stock = st.selectbox("Current Stock (Optional)", stock_options, index=_guess_optional_index(cols, ["stock", "inventory", "balance", "on_hand"]))

        price_options = ["(None)"] + cols
        col_price = st.selectbox("Unit Price (Optional)", price_options, index=_guess_optional_index(cols, ["price", "cost", "lkr", "rate"]))

    column_map = {
        "date": col_date,
        "product": col_prod,
        "quantity": col_qty,
        "current_stock": None if col_stock == "(None - Forecast Only)" else col_stock,
        "unit_price": None if col_price == "(None)" else col_price,
    }

# --- Run Pipeline ---
try:
    with st.spinner("✨ Cleaning data & running parallel AI forecasts..."):
        daily_df, meta_df, audit_report, forecasts = run_cached_pipeline(
            raw_df,
            column_map,
            top_n_products,
            forecast_days,
            evaluate_accuracy,
        )

    has_stock = audit_report["has_stock_data"]
    rec_df = generate_recommendations(
        meta_df,
        forecasts,
        safety_stock_pct=safety_stock_pct,
        forecast_days=forecast_days,
        has_stock_data=has_stock,
    )
except Exception as e:
    st.error(f"Could not process data: {e}")
    st.stop()

# Show info banner if large dataset was auto-filtered to Top N
if audit_report["total_unique_products"] > audit_report["unique_products"]:
    st.info(
        f"⚡ **Big Data Mode Active:** Analyzed Top **{audit_report['unique_products']}** best-selling products "
        f"out of **{audit_report['total_unique_products']:,}** total products in `{audit_report['original_rows']:,}` rows. "
        f"(You can change this limit in the sidebar)."
    )

# --- Modern KPI Cards ---
urgent_count = int((rec_df["status_code"] == "URGENT_ORDER").sum())
overstock_count = int((rec_df["status_code"] == "OVERSTOCK").sum())
total_order_units = int(rec_df["order_qty"].sum())
total_order_budget = float(rec_df["est_order_cost_lkr"].sum())

k1, k2, k3, k4 = st.columns(4)
k1.markdown(_kpi_card_html(t["kpi_urgent"], f"{urgent_count}" if has_stock else "N/A", t["kpi_urgent_sub"], "red"), unsafe_allow_html=True)
k2.markdown(_kpi_card_html(t["kpi_units"], f"{total_order_units:,}", t["kpi_units_sub"], "blue"), unsafe_allow_html=True)
k3.markdown(_kpi_card_html(t["kpi_budget"], f"{total_order_budget:,.0f}" if total_order_budget > 0 else "N/A", t["kpi_budget_sub"], "emerald"), unsafe_allow_html=True)
k4.markdown(_kpi_card_html(t["kpi_overstock"], f"{overstock_count}" if has_stock else "N/A", t["kpi_overstock_sub"], "amber"), unsafe_allow_html=True)

st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)

# --- Main Tabs ---
tab1, tab2, tab3 = st.tabs([t["tab_action"], t["tab_charts"], t["tab_audit"]])
action_col = "action_en" if lang == "English" else "action_si"
reason_col = "reason_en" if lang == "English" else "reason_si"

with tab1:
    priority_items = rec_df[rec_df["status_code"].isin(["URGENT_ORDER", "OVERSTOCK"])].head(6)
    if not priority_items.empty:
        st.subheader(t["alerts_header"])
        alert_cols = st.columns(min(3, len(priority_items)))
        for idx, (_, item) in enumerate(priority_items.iterrows()):
            card_cls = "alert-urgent" if item["status_code"] == "URGENT_ORDER" else "alert-overstock"
            action_color = "#FCA5A5" if item["status_code"] == "URGENT_ORDER" else "#FCD34D"
            with alert_cols[idx % len(alert_cols)]:
                st.markdown(
                    f"""
                    <div class="alert-card {card_cls}">
                        <div class="alert-title">{item['product']}</div>
                        <div class="alert-action" style="color: {action_color};">{item[action_col]}</div>
                        <div class="alert-reason">{item[reason_col]}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        st.divider()

    st.subheader(t["charts_overview"])
    ch1, ch2 = st.columns([1.45, 1])
    with ch1:
        st.plotly_chart(build_stock_vs_demand_chart(rec_df, forecast_days, lang, has_stock), use_container_width=True)
    with ch2:
        st.plotly_chart(build_budget_donut_chart(rec_df, lang), use_container_width=True)

    st.divider()
    st.subheader(t["table_header"])
    f1, f2 = st.columns([1.2, 2])
    with f1:
        search_query = st.text_input("search", placeholder=t["search_placeholder"], label_visibility="collapsed")
    with f2:
        available_statuses = rec_df["status_code"].unique().tolist()
        status_labels = {
            "URGENT_ORDER": "🔴 Urgent",
            "ORDER_SOON": "🟠 Order Soon",
            "FORECAST_ONLY": "📦 Forecast Only",
            "OVERSTOCK": "🟡 Overstock",
            "NEW_ITEM": "🔵 New Item",
            "HEALTHY": "🟢 Healthy",
        }
        selected_statuses = st.multiselect(
            t["filter_label"],
            options=available_statuses,
            default=available_statuses,
            format_func=lambda x: status_labels.get(x, x),
            label_visibility="collapsed",
        )

    filtered_df = rec_df[rec_df["status_code"].isin(selected_statuses)].copy()
    if search_query.strip():
        filtered_df = filtered_df[filtered_df["product"].str.contains(search_query.strip(), case=False, na=False)]

    display_cols = ["product", action_col, "predicted_sales", "order_qty", reason_col]
    if has_stock:
        display_cols.insert(2, "current_stock")
        display_cols.insert(5, "days_of_stock_left")
    if total_order_budget > 0:
        display_cols.insert(-1, "est_order_cost_lkr")
    if evaluate_accuracy:
        display_cols.insert(-1, "wape_pct")

    st.dataframe(
        filtered_df[display_cols],
        use_container_width=True,
        hide_index=True,
        column_config={
            "product": st.column_config.TextColumn("Product" if lang == "English" else "භාණ්ඩය", width="medium"),
            action_col: st.column_config.TextColumn("Recommended Action" if lang == "English" else "නිර්දේශිත පියවර", width="medium"),
            "current_stock": st.column_config.NumberColumn("Stock" if lang == "English" else "දැනට Stock", format="%d"),
            "predicted_sales": st.column_config.NumberColumn(f"Next {forecast_days}d" if lang == "English" else f"දින {forecast_days} අනාවැකිය", format="%d"),
            "order_qty": st.column_config.NumberColumn("Order / Target" if lang == "English" else "Order ප්‍රමාණය", format="%d"),
            "est_order_cost_lkr": st.column_config.NumberColumn("Est. Cost" if lang == "English" else "වියදම", format="%,.0f"),
            "days_of_stock_left": st.column_config.ProgressColumn("Days Left" if lang == "English" else "ඇති දින", format="%.1f d", min_value=0, max_value=60),
            "wape_pct": st.column_config.NumberColumn("Error %", format="%.1f%%"),
            reason_col: st.column_config.TextColumn("AI Explanation" if lang == "English" else "AI පැහැදිලි කිරීම", width="large"),
        },
    )

    po_df = rec_df[rec_df["order_qty"] > 0][
        ["product", "current_stock", "predicted_sales", "order_qty", "unit_price", "est_order_cost_lkr", action_col, reason_col]
    ]
    if not po_df.empty:
        st.download_button(
            label=t["download_po"],
            data=_df_to_excel_bytes(po_df, sheet_name="Purchase_Order"),
            file_name=f"purchase_order_{forecast_days}days.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
        )

with tab2:
    top_l, top_r = st.columns([1.4, 1])
    with top_l:
        selected_prod = st.selectbox(t["select_prod"], rec_df["product"].tolist())
    with top_r:
        demand_shift = st.slider(t["sim_slider"], min_value=-30, max_value=50, value=0, step=5)

    prod_row = rec_df[rec_df["product"] == selected_prod].iloc[0]
    fc_res = forecasts[selected_prod]

    curr_stk_val = int(prod_row["current_stock"]) if pd.notna(prod_row["current_stock"]) else 0
    sim_pred = int(round(prod_row["predicted_sales"] * (1 + demand_shift / 100.0)))
    sim_safety = math.ceil(sim_pred * (safety_stock_pct / 100.0))
    sim_order = max(0, math.ceil((sim_pred + sim_safety) - curr_stk_val))
    sim_cost = sim_order * float(prod_row["unit_price"])

    st.markdown(
        f"""
        <div class="alert-card" style="border-left: 4px solid #6366F1; background: rgba(99, 102, 241, 0.10);">
            <div class="alert-title">{prod_row[action_col]}</div>
            <div class="alert-reason">{prod_row[reason_col]}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Current Stock" if lang == "English" else "දැනට Stock", f"{curr_stk_val:,}" if has_stock else "N/A")
    m2.metric(
        f"Next {forecast_days}d Forecast" if lang == "English" else f"දින {forecast_days} අනාවැකිය",
        f"{sim_pred:,}",
        delta=f"{demand_shift:+d}% simulated" if demand_shift != 0 else f"{prod_row['trend_change_pct']:+.1f}% trend",
    )
    m3.metric(
        "Simulated Order Qty" if lang == "English" else "Order කළ යුතු ප්‍රමාණය",
        f"{sim_order:,}",
        delta=f"{sim_order - int(prod_row['order_qty']):+d} units" if demand_shift != 0 else None,
    )
    m4.metric("Est. Order Cost" if lang == "English" else "ඇස්තමේන්තු වියදම", f"{sim_cost:,.0f}" if sim_cost > 0 else "N/A")

    st.plotly_chart(build_forecast_chart(selected_prod, fc_res, lang, demand_shift_pct=demand_shift), use_container_width=True)

with tab3:
    st.success(f"✅ {t['clean_msg']}")
    a1, a2, a3, a4 = st.columns(4)
    a1.markdown(_kpi_card_html("Original Rows", f"{audit_report['original_rows']:,}", "Raw records uploaded", "blue"), unsafe_allow_html=True)
    a2.markdown(_kpi_card_html("Duplicates Removed", f"{audit_report['duplicates_removed']:,}", "Exact duplicate rows dropped", "amber"), unsafe_allow_html=True)
    a3.markdown(_kpi_card_html("Bad Dates / Qty Fixed", f"{audit_report['invalid_dates_removed'] + audit_report['invalid_qty_removed']:,}", "Missing or negative entries removed", "red"), unsafe_allow_html=True)
    a4.markdown(_kpi_card_html("Name Variants Merged", f"{audit_report['merged_name_variants']:,}", "Case & whitespace cleaned", "emerald"), unsafe_allow_html=True)

    st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)
    st.info(
        f"📅 **Clean Date Range:** `{audit_report['date_range_start']}` → `{audit_report['date_range_end']}`  |  "
        f"📦 **Analyzed Products:** `{audit_report['unique_products']}` / `{audit_report['total_unique_products']:,}`  |  "
        f"📊 **Daily Time-Series Rows:** `{audit_report['final_daily_rows']:,}`"
    )
    with st.expander("🔍 Preview Raw Uploaded Data (First 20 Rows)"):
        st.dataframe(raw_df.head(20), use_container_width=True)