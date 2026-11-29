import io
import math
import re
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.cleaner import clean_sales_data, load_sales_file
from src.forecaster import forecast_all_products
from src.recommender import generate_recommendations

st.set_page_config(
    page_title="StockSense — Sales & Inventory Planner",
    page_icon="S",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Custom CSS: Balanced Slate & Teal Commercial Retail UI ---
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', 'Noto Sans Sinhala', -apple-system, BlinkMacSystemFont, sans-serif !important;
    color: #0F172A;
}

[data-testid="stDecoration"] {
    display: none;
}

/* Fix top padding so Streamlit's top bar never clips the header */
.block-container {
    padding-top: 3.4rem !important;
    padding-bottom: 3rem !important;
    max-width: 1280px;
}

/* Solid Deep-Slate Workspace Header (Clean, No AI Gradients) */
.page-header {
    background-color: #1E293B;
    border-radius: 12px;
    padding: 1.35rem 1.75rem;
    margin-bottom: 1.4rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.75rem;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.08);
}
.page-title {
    font-size: 1.55rem;
    font-weight: 700;
    color: #F8FAFC;
    letter-spacing: -0.02em;
    margin: 0 0 0.25rem 0;
    line-height: 1.25;
}
.page-subtitle {
    font-size: 0.88rem;
    color: #CBD5E1;
    margin: 0;
    line-height: 1.45;
}
.header-meta {
    font-size: 0.78rem;
    font-weight: 600;
    color: #E2E8F0;
    background-color: #334155;
    border: 1px solid #475569;
    padding: 0.4rem 0.85rem;
    border-radius: 6px;
}

/* Crisp White KPI Cards with Subtle Top Accent */
.kpi-card {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-top: 3px solid #0F766E;
    border-radius: 10px;
    padding: 1.05rem 1.2rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    height: 100%;
}
.kpi-top-red { border-top-color: #DC2626; }
.kpi-top-teal { border-top-color: #0F766E; }
.kpi-top-blue { border-top-color: #2563EB; }
.kpi-top-amber { border-top-color: #D97706; }

.kpi-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.4rem;
    margin-bottom: 0.5rem;
}
.kpi-label {
    font-size: 0.75rem;
    font-weight: 700;
    color: #475569;
    text-transform: uppercase;
    letter-spacing: 0.03em;
}
.kpi-value {
    font-size: 1.65rem;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
    line-height: 1.2;
}
.kpi-sub {
    font-size: 0.77rem;
    color: #64748B;
    margin-top: 0.35rem;
}

/* Subtle Status Pills */
.pill {
    display: inline-block;
    padding: 0.14rem 0.55rem;
    border-radius: 999px;
    font-size: 0.71rem;
    font-weight: 600;
    line-height: 1.4;
    white-space: nowrap;
}
.pill-urgent { background: #FEE2E2; color: #991B1B; }
.pill-warn { background: #FEF3C7; color: #92400E; }
.pill-ok { background: #DCFCE7; color: #166534; }
.pill-neutral { background: #E2E8F0; color: #334155; }

/* Notice / Alert Cards */
.notice-card {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 10px;
    padding: 0.95rem 1.15rem;
    margin-bottom: 0.75rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
.notice-urgent { border-left: 3px solid #DC2626; }
.notice-warn { border-left: 3px solid #D97706; }
.notice-info { border-left: 3px solid #0F766E; }

.notice-head {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.5rem;
    margin-bottom: 0.35rem;
}
.notice-title {
    font-size: 0.93rem;
    font-weight: 700;
    color: #0F172A;
}
.notice-action {
    font-size: 0.85rem;
    font-weight: 600;
    color: #1E293B;
    margin-bottom: 0.25rem;
}
.notice-reason {
    font-size: 0.81rem;
    color: #475569;
    line-height: 1.5;
}

/* Section Headings */
.section-title {
    font-size: 1rem;
    font-weight: 700;
    color: #1E293B;
    margin: 0.2rem 0 0.8rem 0;
}

/* Clean Underline Tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 1.5rem;
    background-color: transparent;
    border-bottom: 1px solid #CBD5E1;
    padding-bottom: 0;
}
.stTabs [data-baseweb="tab"] {
    background-color: transparent !important;
    border: none !important;
    border-bottom: 2px solid transparent !important;
    border-radius: 0 !important;
    padding: 0.6rem 0.2rem !important;
    font-size: 0.9rem;
    font-weight: 600;
    color: #64748B;
}
.stTabs [aria-selected="true"] {
    color: #0F766E !important;
    border-bottom: 2px solid #0F766E !important;
}

/* Sidebar Polish */
section[data-testid="stSidebar"] {
    border-right: 1px solid #CBD5E1;
}
.sidebar-brand {
    font-size: 1.15rem;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.02em;
    margin-bottom: 0.15rem;
}
.sidebar-caption {
    font-size: 0.78rem;
    color: #475569;
    margin-bottom: 0.85rem;
}

/* White background for bordered chart containers */
[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #FFFFFF;
    border-radius: 10px;
}

.stDownloadButton button, .stButton button {
    border-radius: 7px !important;
    font-weight: 600 !important;
    font-size: 0.85rem !important;
}
</style>
""",
    unsafe_allow_html=True,
)

TEXT = {
    "English": {
        "brand_sub": "Inventory & Demand Workspace",
        "title": "Sales & Stock Planner",
        "subtitle": "Forecast upcoming demand, plan purchase orders, and spot overstocked items from your sales records.",
        "sidebar_header": "Data Source & Settings",
        "upload_label": "Upload sales file (.xlsx, .csv)",
        "use_demo": "Use sample shop dataset",
        "download_template": "Download blank Excel template",
        "col_map_header": "Column mapping",
        "top_n_label": "Products to analyze (by sales volume)",
        "forecast_days": "Forecast period (days)",
        "safety_stock": "Safety stock buffer (%)",
        "eval_acc": "Show forecast accuracy (WAPE)",
        "kpi_urgent": "Urgent Reorders",
        "kpi_urgent_sub": "Less than 10 days of cover",
        "kpi_units": "Total Units to Order",
        "kpi_units_sub": "Recommended replenishment",
        "kpi_budget": "Estimated Order Cost",
        "kpi_budget_sub": "Calculated from unit prices",
        "kpi_overstock": "Overstocked Items",
        "kpi_overstock_sub": "Excess inventory on hand",
        "tab_action": "Overview & Orders",
        "tab_charts": "Product Forecast & Simulator",
        "tab_audit": "Data Quality",
        "alerts_header": "Items needing attention",
        "charts_overview": "Demand & budget breakdown",
        "table_header": "Inventory action plan",
        "search_placeholder": "Filter by product name...",
        "filter_label": "Status",
        "download_po": "Export Purchase Order (.xlsx)",
        "select_prod": "Product",
        "sim_slider": "Adjust expected demand (%)",
        "clean_msg": "Uploaded records were validated and standardized before running forecasts.",
        "no_data_info": "Upload a sales file from the left panel or enable the sample shop dataset to begin.",
    },
    "සිංහල": {
        "brand_sub": "තොග සහ විකුණුම් පාලන පද්ධතිය",
        "title": "විකුණුම් සහ තොග සැලසුම්කරු",
        "subtitle": "ඔබේ විකුණුම් දත්ත අනුව ඉදිරි ඉල්ලුම පුරෝකථනය කර, නිවැරදි ඇණවුම් ප්‍රමාණ සහ තොග තත්ත්වය බලාගන්න.",
        "sidebar_header": "දත්ත සහ සැකසුම්",
        "upload_label": "විකුණුම් file එක තෝරන්න (.xlsx, .csv)",
        "use_demo": "නියැදි කඩේ දත්ත භාවිතා කරන්න",
        "download_template": "හිස් Excel ආකෘතිය බාගන්න",
        "col_map_header": "Excel / CSV තීරු ගැලපීම",
        "top_n_label": "විශ්ලේෂණය කරන ප්‍රධාන භාණ්ඩ ගණන",
        "forecast_days": "අනාවැකි කාලසීමාව (දින)",
        "safety_stock": "ආරක්ෂිත තොග ප්‍රතිශතය (%)",
        "eval_acc": "නිරවද්‍යතාවය (WAPE) පෙන්වන්න",
        "kpi_urgent": "වහාම ඇණවුම් කළ යුතු",
        "kpi_urgent_sub": "දින 10කට අඩු තොග ඇති භාණ්ඩ",
        "kpi_units": "මුළු ඇණවුම් ඒකක",
        "kpi_units_sub": "නැවත ඇණවුම් කළ යුතු ප්‍රමාණය",
        "kpi_budget": "ඇස්තමේන්තු වියදම",
        "kpi_budget_sub": "ඒකක මිල ගණන් අනුව",
        "kpi_overstock": "අතිරික්ත තොග",
        "kpi_overstock_sub": "අවශ්‍යතාවට වඩා ඇති භාණ්ඩ",
        "tab_action": "සාරාංශය සහ ඇණවුම්",
        "tab_charts": "භාණ්ඩ අනාවැකි සහ Simulator",
        "tab_audit": "දත්ත පිරිසිදු කිරීම",
        "alerts_header": "වහාම අවධානය යොමු කළ යුතු භාණ්ඩ",
        "charts_overview": "ඉල්ලුම සහ වියදම් විශ්ලේෂණය",
        "table_header": "සම්පූර්ණ තොග ක්‍රියාමාර්ග වගුව",
        "search_placeholder": "භාණ්ඩයේ නමින් සොයන්න...",
        "filter_label": "තත්ත්වය",
        "download_po": "ඇණවුම් ලැයිස්තුව බාගන්න (.xlsx)",
        "select_prod": "භාණ්ඩය තෝරන්න",
        "sim_slider": "ඉල්ලුම වෙනස් වීම අත්හදා බලන්න (%)",
        "clean_msg": "අනාවැකි සකස් කිරීමට පෙර දත්ත වල තිබූ දෝෂ ස්වයංක්‍රීයව නිවැරදි කරන ලදී.",
        "no_data_info": "ආරම්භ කිරීමට වම් පැත්තෙන් විකුණුම් file එකක් upload කරන්න හෝ නියැදි කඩේ දත්ත සක්‍රීය කරන්න.",
    },
}


def _strip_leading_emoji(text: str) -> str:
    return re.sub(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF]+\s*", "", str(text)).strip()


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


def _kpi_card_html(
    label: str,
    value: str,
    sub: str,
    accent: str = "teal",
    badge_text: str = "",
    badge_cls: str = "pill-neutral",
) -> str:
    """Single-line HTML prevents Markdown from ever rendering indented lines as code blocks."""
    badge_html = f'<span class="pill {badge_cls}">{badge_text}</span>' if badge_text else ""
    return (
        f'<div class="kpi-card kpi-top-{accent}">'
        f'<div class="kpi-top"><div class="kpi-label">{label}</div>{badge_html}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'<div class="kpi-sub">{sub}</div>'
        f'</div>'
    )


@st.cache_data(show_spinner=False)
def load_cached_file(file_bytes: bytes, file_name: str) -> pd.DataFrame:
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
            name="Current Stock" if lang == "English" else "දැනට තොගය",
            x=top_chart_df["product"],
            y=top_chart_df["current_stock"],
            marker_color="#94A3B8",
        ))
    fig.add_trace(go.Bar(
        name=f"Next {forecast_days}d Demand" if lang == "English" else f"ඉදිරි දින {forecast_days} ඉල්ලුම",
        x=top_chart_df["product"],
        y=top_chart_df["predicted_sales"],
        marker_color="#0F766E",
    ))
    title_en = "On-Hand Stock vs. Projected Demand" if has_stock else f"Projected Demand (Next {forecast_days} Days)"
    title_si = "දැනට ඇති තොගය සහ අපේක්ෂිත ඉල්ලුම" if has_stock else f"ඉදිරි දින {forecast_days} අපේක්ෂිත ඉල්ලුම"
    fig.update_layout(
        barmode="group",
        title=dict(text=title_en if lang == "English" else title_si, font=dict(size=14, color="#0F172A")),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(color="#475569", size=12),
        height=355,
        margin=dict(l=16, r=16, t=52, b=36),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(gridcolor="#F1F5F9", zerolinecolor="#CBD5E1"),
        xaxis=dict(tickangle=-20),
    )
    return fig


def build_budget_donut_chart(rec_df: pd.DataFrame, lang: str) -> go.Figure:
    order_df = rec_df[rec_df["est_order_cost_lkr"] > 0].nlargest(10, "est_order_cost_lkr")
    fig = go.Figure()
    if order_df.empty:
        fig.add_annotation(
            text="No unit price data available",
            showarrow=False,
            font=dict(size=13, color="#64748B"),
        )
    else:
        fig.add_trace(go.Pie(
            labels=order_df["product"],
            values=order_df["est_order_cost_lkr"],
            hole=0.6,
            marker=dict(colors=["#0F766E", "#2563EB", "#D97706", "#475569", "#14B8A6", "#64748B", "#0284C7", "#94A3B8"]),
            textinfo="percent",
            textfont=dict(color="#FFFFFF", size=11),
            hovertemplate="<b>%{label}</b><br>%{value:,.0f} (%{percent})<extra></extra>",
        ))
    fig.update_layout(
        title=dict(
            text="Order Cost Distribution" if lang == "English" else "ඇණවුම් වියදම බෙදී යන ආකාරය",
            font=dict(size=14, color="#0F172A"),
        ),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(color="#475569", size=12),
        height=355,
        margin=dict(l=16, r=16, t=52, b=24),
        legend=dict(orientation="h", yanchor="top", y=-0.06, xanchor="center", x=0.5),
    )
    return fig


def build_forecast_chart(product_name: str, fc_result: dict, lang: str, demand_shift_pct: int = 0) -> go.Figure:
    chart_df = fc_result["forecast_df"]
    fig = go.Figure()

    if fc_result["status"] == "insufficient_data":
        fig.add_trace(go.Bar(
            x=chart_df["ds"], y=chart_df["actual"],
            name="Actual Sales" if lang == "English" else "සැබෑ විකුණුම්",
            marker_color="#0F766E",
        ))
        fig.update_layout(
            title=dict(text=f"{product_name} — Recent Sales", font=dict(size=14, color="#0F172A")),
            paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
            font=dict(color="#475569"), height=400,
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
        fill="toself", fillcolor="rgba(15, 118, 110, 0.14)",
        line=dict(color="rgba(255,255,255,0)"), hoverinfo="skip",
        name="Expected Range" if lang == "English" else "අනාවැකි පරාසය",
    ))
    fig.add_trace(go.Scatter(
        x=past_part["ds"], y=past_part["actual"], mode="lines+markers",
        name="Actual Sales" if lang == "English" else "සැබෑ විකුණුම්",
        line=dict(color="#1E293B", width=2), marker=dict(size=4, color="#1E293B"),
    ))
    fc_label = "Forecast" if lang == "English" else "අනාවැකිය"
    if demand_shift_pct != 0:
        fc_label += f" ({demand_shift_pct:+d}%)"
    fig.add_trace(go.Scatter(
        x=future_part["ds"], y=sim_yhat, mode="lines",
        name=fc_label, line=dict(color="#0F766E", width=2.8, dash="dash"),
    ))
    fig.add_vline(x=last_actual_date, line_width=1.2, line_dash="dot", line_color="#94A3B8")

    fig.update_layout(
        title=dict(text=f"{product_name} — Sales History & Projection", font=dict(size=14, color="#0F172A")),
        xaxis_title="Date" if lang == "English" else "දිනය",
        yaxis_title="Daily Units" if lang == "English" else "දෛනික ඒකක",
        hovermode="x unified",
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
        font=dict(color="#475569", size=12), height=420,
        margin=dict(l=16, r=16, t=54, b=24),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        yaxis=dict(gridcolor="#F1F5F9", zerolinecolor="#CBD5E1"),
        xaxis=dict(gridcolor="#F8FAFC"),
    )
    return fig


# --- Sidebar ---
with st.sidebar:
    st.markdown('<div class="sidebar-brand">StockSense</div>', unsafe_allow_html=True)
    lang = st.radio("Language / භාෂාව", ["English", "සිංහල"], horizontal=True, label_visibility="collapsed")
    t = TEXT[lang]
    st.markdown(f'<div class="sidebar-caption">{t["brand_sub"]}</div>', unsafe_allow_html=True)

    st.divider()
    st.markdown(f"**{t['sidebar_header']}**")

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
    top_n_choice = st.selectbox(t["top_n_label"], [10, 15, 25, 50, "All"], index=1)
    top_n_products = None if isinstance(top_n_choice, str) else int(top_n_choice)

    forecast_days = st.select_slider(t["forecast_days"], options=[30, 60, 90], value=30)
    safety_stock_pct = st.slider(t["safety_stock"], min_value=0, max_value=40, value=15, step=5)
    evaluate_accuracy = st.toggle(t["eval_acc"], value=False)

# --- Load Raw Data ---
raw_df = None
source_label = "Sample Shop Data"
if uploaded_file is not None:
    source_label = uploaded_file.name
    try:
        with st.spinner(f"Reading {uploaded_file.name}..."):
            raw_df = load_cached_file(uploaded_file.getvalue(), uploaded_file.name)
    except Exception as e:
        st.error(f"Could not read file: {e}")
elif use_demo and demo_path.exists():
    raw_df = load_cached_file(demo_path.read_bytes(), demo_path.name)

# --- Solid Deep-Slate Page Header ---
st.markdown(
    f'<div class="page-header">'
    f'<div><div class="page-title">{t["title"]}</div><div class="page-subtitle">{t["subtitle"]}</div></div>'
    f'<div class="header-meta">Source: {source_label}</div>'
    f'</div>',
    unsafe_allow_html=True,
)

if raw_df is None:
    st.info(t["no_data_info"])
    st.stop()

# --- Column Mapping ---
cols = list(raw_df.columns)
with st.sidebar:
    with st.expander(t["col_map_header"], expanded=(uploaded_file is not None)):
        col_date = st.selectbox("Date *", cols, index=_guess_column_index(cols, ["date", "day", "time", "invoice"], 0))
        col_prod = st.selectbox("Product / Item *", cols, index=_guess_column_index(cols, ["item", "product", "desc", "sub-category", "sku", "name"], 1))
        col_qty = st.selectbox("Quantity / Sales *", cols, index=_guess_column_index(cols, ["qty", "quantity", "sales", "sold", "units"], 2))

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
    with st.spinner("Processing sales records and calculating projections..."):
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
    st.error(f"Could not process dataset: {e}")
    st.stop()

if audit_report["total_unique_products"] > audit_report["unique_products"]:
    st.caption(
        f"Showing top {audit_report['unique_products']} products by sales volume out of "
        f"{audit_report['total_unique_products']:,} products ({audit_report['original_rows']:,} rows). "
        f"Adjust the limit in the left sidebar."
    )

# --- KPI Row ---
urgent_count = int((rec_df["status_code"] == "URGENT_ORDER").sum())
overstock_count = int((rec_df["status_code"] == "OVERSTOCK").sum())
total_order_units = int(rec_df["order_qty"].sum())
total_order_budget = float(rec_df["est_order_cost_lkr"].sum())

k1, k2, k3, k4 = st.columns(4)
k1.markdown(
    _kpi_card_html(
        t["kpi_urgent"],
        f"{urgent_count}" if has_stock else "—",
        t["kpi_urgent_sub"],
        accent="red",
        badge_text="Action needed" if urgent_count > 0 else "Clear",
        badge_cls="pill-urgent" if urgent_count > 0 else "pill-ok",
    ),
    unsafe_allow_html=True,
)
k2.markdown(
    _kpi_card_html(
        t["kpi_units"],
        f"{total_order_units:,}",
        t["kpi_units_sub"],
        accent="blue",
        badge_text=f"{forecast_days}d plan",
        badge_cls="pill-neutral",
    ),
    unsafe_allow_html=True,
)
k3.markdown(
    _kpi_card_html(
        t["kpi_budget"],
        f"{total_order_budget:,.0f}" if total_order_budget > 0 else "—",
        t["kpi_budget_sub"],
        accent="teal",
    ),
    unsafe_allow_html=True,
)
k4.markdown(
    _kpi_card_html(
        t["kpi_overstock"],
        f"{overstock_count}" if has_stock else "—",
        t["kpi_overstock_sub"],
        accent="amber",
        badge_text="Review" if overstock_count > 0 else "Healthy",
        badge_cls="pill-warn" if overstock_count > 0 else "pill-ok",
    ),
    unsafe_allow_html=True,
)

st.markdown('<div style="height: 16px;"></div>', unsafe_allow_html=True)

# --- Main Tabs ---
tab1, tab2, tab3 = st.tabs([t["tab_action"], t["tab_charts"], t["tab_audit"]])
action_col = "action_en" if lang == "English" else "action_si"
reason_col = "reason_en" if lang == "English" else "reason_si"

with tab1:
    st.markdown('<div style="height: 10px;"></div>', unsafe_allow_html=True)

    # 1. Priority Items
    priority_items = rec_df[rec_df["status_code"].isin(["URGENT_ORDER", "OVERSTOCK"])].head(6)
    if not priority_items.empty:
        st.markdown(f'<div class="section-title">{t["alerts_header"]}</div>', unsafe_allow_html=True)
        alert_cols = st.columns(min(3, len(priority_items)))
        for idx, (_, item) in enumerate(priority_items.iterrows()):
            is_urgent = item["status_code"] == "URGENT_ORDER"
            card_cls = "notice-urgent" if is_urgent else "notice-warn"
            pill_cls = "pill-urgent" if is_urgent else "pill-warn"
            pill_lbl = "Urgent" if is_urgent else "Overstock"
            clean_action = _strip_leading_emoji(item[action_col])
            with alert_cols[idx % len(alert_cols)]:
                st.markdown(
                    f'<div class="notice-card {card_cls}">'
                    f'<div class="notice-head"><div class="notice-title">{item["product"]}</div>'
                    f'<span class="pill {pill_cls}">{pill_lbl}</span></div>'
                    f'<div class="notice-action">{clean_action}</div>'
                    f'<div class="notice-reason">{item[reason_col]}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
        st.markdown('<div style="height: 8px;"></div>', unsafe_allow_html=True)

    # 2. Charts
    st.markdown(f'<div class="section-title">{t["charts_overview"]}</div>', unsafe_allow_html=True)
    ch1, ch2 = st.columns([1.45, 1])
    with ch1:
        with st.container(border=True):
            st.plotly_chart(build_stock_vs_demand_chart(rec_df, forecast_days, lang, has_stock), use_container_width=True)
    with ch2:
        with st.container(border=True):
            st.plotly_chart(build_budget_donut_chart(rec_df, lang), use_container_width=True)

    st.markdown('<div style="height: 12px;"></div>', unsafe_allow_html=True)

    # 3. Inventory Table
    st.markdown(f'<div class="section-title">{t["table_header"]}</div>', unsafe_allow_html=True)
    f1, f2 = st.columns([1.2, 2])
    with f1:
        search_query = st.text_input("search", placeholder=t["search_placeholder"], label_visibility="collapsed")
    with f2:
        available_statuses = rec_df["status_code"].unique().tolist()
        status_labels = {
            "URGENT_ORDER": "Urgent",
            "ORDER_SOON": "Order Soon",
            "FORECAST_ONLY": "Forecast Only",
            "OVERSTOCK": "Overstock",
            "NEW_ITEM": "New Item",
            "HEALTHY": "Healthy",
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

    filtered_df[action_col] = filtered_df[action_col].apply(_strip_leading_emoji)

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
            action_col: st.column_config.TextColumn("Action" if lang == "English" else "නිර්දේශිත පියවර", width="medium"),
            "current_stock": st.column_config.NumberColumn("On Hand" if lang == "English" else "දැනට තොගය", format="%d"),
            "predicted_sales": st.column_config.NumberColumn(f"Next {forecast_days}d" if lang == "English" else f"දින {forecast_days} ඉල්ලුම", format="%d"),
            "order_qty": st.column_config.NumberColumn("Order Qty" if lang == "English" else "ඇණවුම් ප්‍රමාණය", format="%d"),
            "est_order_cost_lkr": st.column_config.NumberColumn("Est. Cost" if lang == "English" else "වියදම", format="%,.0f"),
            "days_of_stock_left": st.column_config.ProgressColumn("Cover (Days)" if lang == "English" else "ප්‍රමාණවත් දින", format="%.1f d", min_value=0, max_value=60),
            "wape_pct": st.column_config.NumberColumn("Error %", format="%.1f%%"),
            reason_col: st.column_config.TextColumn("Notes" if lang == "English" else "විස්තරය", width="large"),
        },
    )

    po_df = rec_df[rec_df["order_qty"] > 0][
        ["product", "current_stock", "predicted_sales", "order_qty", "unit_price", "est_order_cost_lkr", action_col, reason_col]
    ].copy()
    if not po_df.empty:
        po_df[action_col] = po_df[action_col].apply(_strip_leading_emoji)
        st.download_button(
            label=t["download_po"],
            data=_df_to_excel_bytes(po_df, sheet_name="Purchase_Order"),
            file_name=f"purchase_order_{forecast_days}days.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
        )

with tab2:
    st.markdown('<div style="height: 10px;"></div>', unsafe_allow_html=True)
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
        f'<div class="notice-card notice-info">'
        f'<div class="notice-action">{_strip_leading_emoji(prod_row[action_col])}</div>'
        f'<div class="notice-reason">{prod_row[reason_col]}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("On Hand" if lang == "English" else "දැනට තොගය", f"{curr_stk_val:,}" if has_stock else "—")
    m2.metric(
        f"Next {forecast_days}d Demand" if lang == "English" else f"දින {forecast_days} අනාවැකිය",
        f"{sim_pred:,}",
        delta=f"{demand_shift:+d}% adjusted" if demand_shift != 0 else f"{prod_row['trend_change_pct']:+.1f}% trend",
    )
    m3.metric(
        "Recommended Order" if lang == "English" else "ඇණවුම් ප්‍රමාණය",
        f"{sim_order:,}",
        delta=f"{sim_order - int(prod_row['order_qty']):+d} units" if demand_shift != 0 else None,
    )
    m4.metric("Est. Order Cost" if lang == "English" else "ඇස්තමේන්තු වියදම", f"{sim_cost:,.0f}" if sim_cost > 0 else "—")

    with st.container(border=True):
        st.plotly_chart(build_forecast_chart(selected_prod, fc_res, lang, demand_shift_pct=demand_shift), use_container_width=True)

with tab3:
    st.markdown('<div style="height: 10px;"></div>', unsafe_allow_html=True)
    st.caption(t["clean_msg"])

    a1, a2, a3, a4 = st.columns(4)
    a1.markdown(_kpi_card_html("Original Rows", f"{audit_report['original_rows']:,}", "Records in uploaded file", accent="blue"), unsafe_allow_html=True)
    a2.markdown(_kpi_card_html("Duplicates Dropped", f"{audit_report['duplicates_removed']:,}", "Exact duplicate entries", accent="amber"), unsafe_allow_html=True)
    a3.markdown(_kpi_card_html("Invalid Rows Fixed", f"{audit_report['invalid_dates_removed'] + audit_report['invalid_qty_removed']:,}", "Bad dates or non-positive qty", accent="red"), unsafe_allow_html=True)
    a4.markdown(_kpi_card_html("Names Standardized", f"{audit_report['merged_name_variants']:,}", "Case & spacing normalized", accent="teal"), unsafe_allow_html=True)

    st.markdown('<div style="height: 14px;"></div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="notice-card notice-info"><div class="notice-reason">'
        f'<strong>Date Range:</strong> {audit_report["date_range_start"]} to {audit_report["date_range_end"]} &nbsp;&nbsp;|&nbsp;&nbsp; '
        f'<strong>Products Analyzed:</strong> {audit_report["unique_products"]} of {audit_report["total_unique_products"]:,} &nbsp;&nbsp;|&nbsp;&nbsp; '
        f'<strong>Daily Series Rows:</strong> {audit_report["final_daily_rows"]:,}'
        f'</div></div>',
        unsafe_allow_html=True,
    )
    with st.expander("Preview raw uploaded data (first 20 rows)"):
        st.dataframe(raw_df.head(20), use_container_width=True)