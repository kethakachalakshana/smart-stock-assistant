import html
import io
import math
import os
import re
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from src.assistant import ask_inventory_assistant
from src.cleaner import clean_sales_data, load_sales_file
from src.forecaster import forecast_all_products
from src.recommender import generate_recommendations

APP_NAME = "StockPulse"
MAX_CHAT_TURNS = 15

st.set_page_config(
    page_title=f"{APP_NAME} — Sales & Inventory Planner",
    page_icon="S",
    layout="wide",
    initial_sidebar_state="collapsed",
)

components.html(
    """
    <script>
    const meta = window.parent.document.querySelector('meta[name="viewport"]');
    if (meta) {
        meta.setAttribute('content', 'width=device-width, initial-scale=1.0, maximum-scale=5.0, user-scalable=yes');
    }
    </script>
    """,
    height=0,
)

LOGO_SVG = (
    '<svg width="40" height="40" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg">'
    '<defs><linearGradient id="neonGrad" x1="0" y1="0" x2="40" y2="40" gradientUnits="userSpaceOnUse">'
    '<stop offset="0%" stop-color="#10B981"/><stop offset="100%" stop-color="#06B6D4"/>'
    '</linearGradient></defs>'
    '<rect width="40" height="40" rx="10" fill="#0F172A" stroke="url(#neonGrad)" stroke-width="1.8"/>'
    '<rect x="9.5" y="10.5" width="21" height="4.2" rx="1.5" fill="#FFFFFF"/>'
    '<rect x="9.5" y="17.9" width="14.5" height="4.2" rx="1.5" fill="#34D399"/>'
    '<rect x="9.5" y="25.3" width="21" height="4.2" rx="1.5" fill="#22D3EE"/>'
    '</svg>'
)

ICON_ALERT = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#FB7185" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/>'
    '<line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>'
)
ICON_BOX = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#34D399" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>'
    '<polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>'
)
ICON_WALLET = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#22D3EE" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="20" height="14" rx="2"/>'
    '<line x1="2" y1="10" x2="22" y2="10"/></svg>'
)
ICON_TREND_DOWN = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#FBBF24" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round"><polyline points="23 18 13.5 8.5 8.5 13.5 1 6"/>'
    '<polyline points="17 18 23 18 23 12"/></svg>'
)

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', 'Noto Sans Sinhala', -apple-system, BlinkMacSystemFont, sans-serif !important;
    color: #F3F4F6;
}

.stApp {
    background: radial-gradient(circle at 12% 0%, rgba(16, 185, 129, 0.09) 0%, rgba(9, 13, 22, 1) 42%),
                radial-gradient(circle at 88% 8%, rgba(6, 182, 212, 0.07) 0%, rgba(9, 13, 22, 1) 45%),
                #090D16 !important;
}

[data-testid="stDecoration"],
[data-testid="collapsedControl"],
section[data-testid="stSidebar"] {
    display: none !important;
}

[data-testid="stElementToolbarButton"]:has(button[aria-label="Download as CSV"]),
[data-testid="stElementToolbarButton"] button[aria-label="Download as CSV"],
[data-testid="stElementToolbar"] button[title="Download as CSV"] {
    display: none !important;
}

.block-container {
    padding-top: 2.6rem !important;
    padding-bottom: 2.5rem !important;
    max-width: 1400px;
}

.brand-lockup {
    display: flex;
    align-items: center;
    gap: 0.85rem;
}
.brand-logo {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    filter: drop-shadow(0 0 10px rgba(16, 185, 129, 0.35));
}
.brand-text-wrap {
    display: flex;
    flex-direction: column;
    gap: 0.12rem;
}
.brand-title-line {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    flex-wrap: wrap;
}
.brand-name {
    font-size: 1.38rem;
    font-weight: 700;
    background: linear-gradient(90deg, #FFFFFF 0%, #A7F3D0 65%, #67E8F9 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    letter-spacing: -0.03em;
    line-height: 1.15;
}
.brand-subtitle {
    font-size: 0.8rem;
    color: #9CA3AF;
    font-weight: 500;
    line-height: 1.25;
}

.top-divider {
    height: 1px;
    background: linear-gradient(90deg, rgba(16, 185, 129, 0.35), rgba(31, 41, 55, 0.8) 50%, rgba(6, 182, 212, 0.25));
    margin: 0.7rem 0 0.95rem 0;
}

.ledger-bar {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    background: rgba(17, 24, 39, 0.82);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(55, 65, 81, 0.85);
    border-radius: 14px;
    margin: 0.9rem 0 1.2rem 0;
    overflow: hidden;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.ledger-cell {
    padding: 1rem 1.25rem;
    border-right: 1px solid rgba(55, 65, 81, 0.65);
    transition: all 0.2s ease;
}
.ledger-cell:hover {
    background: rgba(31, 41, 55, 0.65);
}
.ledger-cell:last-child {
    border-right: none;
}
.ledger-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 0.38rem;
}
.ledger-label {
    font-size: 0.72rem;
    font-weight: 700;
    color: #9CA3AF;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
.ledger-main {
    display: flex;
    align-items: baseline;
    gap: 0.55rem;
    flex-wrap: wrap;
}
.ledger-val {
    font-size: 1.55rem;
    font-weight: 700;
    color: #F9FAFB;
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.025em;
}
.ledger-hint {
    font-size: 0.76rem;
    color: #9CA3AF;
}
.badge-red {
    font-size: 0.72rem;
    font-weight: 600;
    color: #FDA4AF;
    background: rgba(244, 63, 94, 0.16);
    border: 1px solid rgba(244, 63, 94, 0.35);
    padding: 0.12rem 0.5rem;
    border-radius: 6px;
    box-shadow: 0 0 10px rgba(244, 63, 94, 0.15);
}
.badge-amber {
    font-size: 0.72rem;
    font-weight: 600;
    color: #FCD34D;
    background: rgba(245, 158, 11, 0.15);
    border: 1px solid rgba(245, 158, 11, 0.35);
    padding: 0.12rem 0.5rem;
    border-radius: 6px;
}
.badge-teal {
    font-size: 0.72rem;
    font-weight: 600;
    color: #34D399;
    background: rgba(16, 185, 129, 0.14);
    border: 1px solid rgba(16, 185, 129, 0.35);
    padding: 0.12rem 0.5rem;
    border-radius: 6px;
    box-shadow: 0 0 10px rgba(16, 185, 129, 0.15);
}

@media (max-width: 860px) {
    .ledger-bar { grid-template-columns: repeat(2, 1fr); }
    .ledger-cell { border-bottom: 1px solid rgba(55, 65, 81, 0.65); }
}

.pane-title {
    font-size: 1rem;
    font-weight: 700;
    color: #F9FAFB;
    letter-spacing: -0.01em;
}
.pane-sub {
    font-size: 0.78rem;
    color: #9CA3AF;
    margin-top: 0.12rem;
}

.inspector-banner {
    background: rgba(15, 23, 42, 0.9);
    border: 1px solid rgba(52, 211, 153, 0.28);
    border-left: 3.5px solid #10B981;
    border-radius: 10px;
    padding: 0.95rem 1.1rem;
    margin-bottom: 0.95rem;
    box-shadow: 0 0 18px rgba(16, 185, 129, 0.08);
}
.inspector-banner-urgent {
    border-left-color: #F43F5E;
    background: rgba(136, 19, 55, 0.18);
    border-color: rgba(244, 63, 94, 0.35);
    box-shadow: 0 0 18px rgba(244, 63, 94, 0.12);
}
.inspector-banner-warn {
    border-left-color: #F59E0B;
    background: rgba(120, 53, 15, 0.2);
    border-color: rgba(245, 158, 11, 0.35);
}

.insp-prod {
    font-size: 1.08rem;
    font-weight: 700;
    color: #FFFFFF;
    margin-bottom: 0.22rem;
}
.insp-action {
    font-size: 0.86rem;
    font-weight: 600;
    color: #E5E7EB;
    margin-bottom: 0.25rem;
}
.insp-reason {
    font-size: 0.81rem;
    color: #9CA3AF;
    line-height: 1.5;
}

.mini-stats {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 0.65rem;
    margin-bottom: 0.85rem;
}
.mini-box {
    background: rgba(15, 23, 42, 0.85);
    border: 1px solid rgba(55, 65, 81, 0.8);
    border-radius: 9px;
    padding: 0.68rem 0.85rem;
    transition: border-color 0.2s ease;
}
.mini-box:hover {
    border-color: rgba(34, 211, 238, 0.45);
}
.mini-lbl {
    font-size: 0.7rem;
    font-weight: 700;
    color: #9CA3AF;
    text-transform: uppercase;
    letter-spacing: 0.03em;
}
.mini-val {
    font-size: 1.2rem;
    font-weight: 700;
    color: #F9FAFB;
    font-variant-numeric: tabular-nums;
    margin: 0.12rem 0;
}
.mini-delta {
    font-size: 0.73rem;
    color: #22D3EE;
    font-weight: 600;
}

[data-testid="stVerticalBlockBorderWrapper"] {
    background: rgba(17, 24, 39, 0.78) !important;
    backdrop-filter: blur(10px);
    border-color: rgba(55, 65, 81, 0.85) !important;
    border-radius: 14px !important;
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.stDownloadButton button,
.stButton button,
[data-testid="stPopover"] button {
    border-radius: 9px !important;
    font-weight: 600 !important;
    font-size: 0.84rem !important;
    transition: all 0.18s ease !important;
}

button[kind="primary"] {
    background: linear-gradient(135deg, #10B981 0%, #059669 100%) !important;
    color: #04130E !important;
    border: 1px solid #34D399 !important;
    box-shadow: 0 0 16px rgba(16, 185, 129, 0.35) !important;
}
button[kind="primary"]:hover {
    box-shadow: 0 0 22px rgba(16, 185, 129, 0.55) !important;
    transform: translateY(-1px);
}

button[kind="secondary"] {
    background: rgba(17, 24, 39, 0.85) !important;
    color: #D1D5DB !important;
    border: 1px solid rgba(55, 65, 81, 0.9) !important;
}
button[kind="secondary"]:hover {
    border-color: rgba(52, 211, 153, 0.55) !important;
    color: #FFFFFF !important;
    box-shadow: 0 0 12px rgba(16, 185, 129, 0.18) !important;
}

.audit-row {
    display: flex;
    justify-content: space-between;
    padding: 0.62rem 0.2rem;
    border-bottom: 1px solid rgba(55, 65, 81, 0.65);
    font-size: 0.87rem;
}
.audit-row:last-child { border-bottom: none; }
.audit-k { color: #9CA3AF; font-weight: 500; }
.audit-v { color: #34D399; font-weight: 700; font-variant-numeric: tabular-nums; }

.quick-lbl {
    font-size: 0.74rem;
    font-weight: 700;
    color: #22D3EE;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin: 0.6rem 0 0.45rem 0;
}

.nsewdrag {
    pointer-events: none !important;
}
</style>
""",
    unsafe_allow_html=True,
)

TEXT = {
    "English": {
        "brand_topic": "Sales & Inventory Planner",
        "nav_workbench": "Order Workbench",
        "nav_analytics": "Analytics & Charts",
        "nav_audit": "Data Quality",
        "nav_assistant": "Ask Assistant",
        "reset_data_btn": "Clear Data",
        "settings_btn": "Upload & Settings",
        "export_btn": "Export PO",
        "export_table_btn": "Export",
        "upload_label": "Upload sales file (.xlsx, .csv)",
        "append_mode": "Append to existing uploaded data",
        "clear_uploaded": "Clear uploaded data",
        "use_demo": "Use sample shop dataset",
        "download_template": "Blank Excel template",
        "col_map_header": "Column mapping",
        "col_date": "Date *",
        "col_prod": "Product / Item *",
        "col_qty": "Quantity / Sales *",
        "col_stock": "Current Stock",
        "col_price": "Unit Price",
        "col_supplier": "Supplier (Optional)",
        "col_shelf_life": "Shelf Life Days (Optional)",
        "opt_none_forecast": "(None - Forecast Only)",
        "opt_none": "(None)",
        "top_n_label": "Products to analyze",
        "top_n_all_warn": "Analyzing 'All' products on large files can take longer on cloud hosting. For faster results, choose 20–50 products.",
        "forecast_days": "Forecast period (days)",
        "safety_stock": "Safety stock buffer (%)",
        "lead_time": "Supplier lead time (days)",
        "pack_size": "Order pack / case size",
        "profit_margin": "Profit margin on price (%)",
        "profit_margin_help": "Set >0% if your file lists Selling Price (MRP) so Order Budget reflects Wholesale Cost.",
        "perishable_cap": "Perishable order cap (days)",
        "perishable_cap_help": "Caps reorder quantities for short-shelf-life items (fresh milk, yoghurt, bread, eggs, etc.).",
        "remove_dups": "Remove duplicate rows",
        "remove_dups_help": "Turn off if your POS exports individual customer bills without timestamps or invoice IDs.",
        "adjust_stockouts": "Adjust stockout bias",
        "adjust_stockouts_help": "Replaces zero-sale stockout days with active-day median demand so forecasts aren't underestimated.",
        "eval_acc": "Show forecast error (WAPE)",
        "kpi_urgent": "Urgent Reorders",
        "kpi_units": "Total Order Qty",
        "kpi_budget": "Est. Order Budget",
        "kpi_overstock": "Overstocked",
        "badge_urgent": "<10d cover",
        "badge_clear": "All clear",
        "badge_plan": "{d}d plan",
        "badge_over": "Reduce / discount",
        "badge_balanced": "Balanced",
        "badge_lkr": "LKR est.",
        "badge_lkr_wholesale": "LKR wholesale",
        "list_title": "Inventory Queue",
        "list_hint": "Select any product row to inspect its forecast & simulate demand",
        "supplier_filter_all": "All Suppliers",
        "partial_catalog_note": "Showing top {shown} of {total:,} products by sales volume. Change 'Products to analyze' in Upload & Settings to view all.",
        "wa_po_title": "WhatsApp Supplier PO (1-Click Copy)",
        "insp_title": "Product Inspector & Simulator",
        "mini_demand": "{d}d Demand",
        "mini_order": "Order Qty",
        "mini_cost": "Est. Cost",
        "delta_vs_base": "{d:+d} vs base",
        "delta_trend": "{t:+.1f}% trend",
        "delta_adj": "{s:+d}% adj.",
        "search_placeholder": "Search product...",
        "sim_slider": "What-if demand change (%)",
        "no_data_info": "Click 'Upload & Settings' in the top right to upload a sales file or enable the sample dataset.",
        "empty_rec_warn": "No valid sales records remained after cleaning. Please check your Date, Product, and Quantity column mapping.",
        "err_read": "Could not read uploaded file",
        "err_process": "Could not process dataset",
        "breakdown_title": "Full Cost & Coverage Breakdown",
        "audit_title": "Data Cleaning Summary",
        "audit_sub": "Automatic checks performed before forecasting",
        "audit_orig": "Original rows uploaded",
        "audit_dup": "Duplicate entries removed",
        "audit_inv": "Invalid dates / quantities fixed",
        "audit_returns": "Customer returns netted",
        "audit_stockouts": "Stockout days adjusted",
        "audit_norm": "Product names standardized",
        "audit_range": "Date coverage",
        "audit_prods": "Products analyzed",
        "audit_daily": "Daily time-series rows",
        "raw_sample_title": "Raw Data Sample (First 20 Rows)",
        "status_labels": {
            "URGENT_ORDER": "Urgent",
            "ORDER_SOON": "Order Soon",
            "FORECAST_ONLY": "Forecast Only",
            "OVERSTOCK": "Overstock",
            "NEW_ITEM": "New Item",
            "HEALTHY": "Healthy",
        },
        "chat_title": "Shop Inventory Assistant",
        "chat_sub": "Ask questions about your stock, budgets, or supplier orders in English, Sinhala, or Singlish.",
        "chat_clear": "Clear Chat",
        "chat_quota_badge": "Session quota: {rem}/{max} questions left",
        "chat_quota_reached": "Session limit reached ({max} questions). Refresh the page to start a new session.",
        "chat_quick_lbl": "Quick Questions",
        "chat_placeholder": "Ask in English, Sinhala, or Singlish (e.g., '5 laks walin mulinma ganna oni monawada?')",
        "chat_welcome": "Hello! I have reviewed your latest shop stock and demand forecasts. Click a quick question above or type anything in English, Sinhala, or Singlish.",
        "quick_prompts": [
            ("Prioritize orders on a budget", "If I only have LKR 500,000 right now, which urgent items should I order first and how many units of each?"),
            ("How to clear overstock?", "Which items are overstocked and tying up cash? Suggest practical ways or discounts to move them faster."),
            ("Draft supplier WhatsApp PO", "Write a clean, ready-to-send WhatsApp message to my supplier listing all urgent items I need to order."),
        ],
    },
    "සිංහල": {
        "brand_topic": "විකුණුම් සහ තොග සැලසුම්කරු",
        "nav_workbench": "ඇණවුම් පුවරුව",
        "nav_analytics": "විශ්ලේෂණ ප්‍රස්තාර",
        "nav_audit": "දත්ත පරීක්ෂාව",
        "nav_assistant": "AI සහායක",
        "reset_data_btn": "දත්ත ඉවත් කරන්න",
        "settings_btn": "File Upload සහ සැකසුම්",
        "export_btn": "ඇණවුම බාගන්න",
        "export_table_btn": "බාගන්න",
        "upload_label": "විකුණුම් file එක (.xlsx, .csv)",
        "append_mode": "පෙර දැමූ දත්තවලට අලුත් file එක එකතු කරන්න",
        "clear_uploaded": "Saved දත්ත මකන්න",
        "use_demo": "නියැදි කඩේ දත්ත භාවිතා කරන්න",
        "download_template": "හිස් Excel ආකෘතිය",
        "col_map_header": "තීරු ගැලපීම (Column mapping)",
        "col_date": "දිනය (Date) *",
        "col_prod": "භාණ්ඩය (Product) *",
        "col_qty": "විකුණුම් ප්‍රමාණය *",
        "col_stock": "දැනට තොගය (Stock)",
        "col_price": "ඒකක මිල (Unit Price)",
        "col_supplier": "සැපයුම්කරු (Supplier)",
        "col_shelf_life": "කල් ඉකුත් වන දින (Shelf Life)",
        "opt_none_forecast": "(නැත - අනාවැකිය පමණයි)",
        "opt_none": "(නැත)",
        "top_n_label": "විශ්ලේෂණය කරන භාණ්ඩ ගණන",
        "top_n_all_warn": "ලොකු files වල 'All' (සියලුම භාණ්ඩ) තේරූ විට විශ්ලේෂණයට වැඩි වෙලාවක් ගතවිය හැක. ඉක්මන් ප්‍රතිඵල සඳහා භාණ්ඩ 20–50 අතර තෝරන්න.",
        "forecast_days": "අනාවැකි කාලසීමාව (දින)",
        "safety_stock": "ආරක්ෂිත තොගය (%)",
        "lead_time": "බඩු ලැබීමට ගතවන දින (Lead Time)",
        "pack_size": "ඇණවුම් පැකට් / පෙට්ටි ප්‍රමාණය",
        "profit_margin": "ලාභ ආන්තිකය / Profit Margin (%)",
        "profit_margin_help": "ඔබේ file එකේ තියෙන්නේ විකුණුම් මිල (MRP) නම්, තොග මිල ඇස්තමේන්තු කිරීමට ලාභ ප්‍රතිශතය මෙහි දෙන්න.",
        "perishable_cap": "ඉක්මනින් නරක් වන භාණ්ඩ සීමාව (දින)",
        "perishable_cap_help": "කිරි, යෝගට්, පාන්, බිත්තර වැනි ඉක්මනින් කල් ඉකුත් වන භාණ්ඩ වැඩි දින ගණනකට ඇණවුම් වීම වළක්වයි.",
        "remove_dups": "අනුපිටපත් (Duplicates) ඉවත් කරන්න",
        "remove_dups_help": "වෙලාව හෝ බිල් අංකය නැති POS බිල්පත් file එකක් නම් මෙය Off කරන්න.",
        "adjust_stockouts": "තොග අවසන් වූ දින නිවැරදි කරන්න",
        "adjust_stockouts_help": "භාණ්ඩ ඉවර වී තිබූ දින නිසා ඉදිරි අනාවැකිය අඩුවෙන් ගණනය වීම වළක්වයි.",
        "eval_acc": "නිරවද්‍යතාවය (WAPE) පෙන්වන්න",
        "kpi_urgent": "වහාම ඇණවුම් කළ යුතු",
        "kpi_units": "මුළු ඇණවුම් ඒකක",
        "kpi_budget": "ඇස්තමේන්තු වියදම",
        "kpi_overstock": "අතිරික්ත තොග",
        "badge_urgent": "දින 10ට අඩුයි",
        "badge_clear": "ගැටලු නැත",
        "badge_plan": "දින {d} සැලසුම",
        "badge_over": "අඩු කරන්න / Discount",
        "badge_balanced": "සමතුලිතයි",
        "badge_lkr": "රු. ඇස්තමේන්තුව",
        "badge_lkr_wholesale": "රු. තොග මිල",
        "list_title": "තොග ක්‍රියාමාර්ග ලැයිස්තුව",
        "list_hint": "අනාවැකිය බැලීමට පහළ ඕනෑම භාණ්ඩයක් click කරන්න",
        "supplier_filter_all": "සියලුම සැපයුම්කරුවන්",
        "partial_catalog_note": "මුළු භාණ්ඩ {total:,}න් වැඩියෙන්ම විකිණෙන භාණ්ඩ {shown}ක් පෙන්වයි. සියල්ල බැලීමට 'File Upload සහ සැකසුම්' තුළින් වෙනස් කරන්න.",
        "wa_po_title": "Supplier ට යවන WhatsApp ඇණවුම (Copy කරගන්න)",
        "insp_title": "භාණ්ඩ විස්තර සහ Simulator",
        "mini_demand": "දින {d} ඉල්ලුම",
        "mini_order": "ඇණවුම් ප්‍රමාණය",
        "mini_cost": "ඇස්තමේන්තු වියදම",
        "delta_vs_base": "මුල් ඇණවුමට {d:+d}",
        "delta_trend": "{t:+.1f}% ප්‍රවණතාව",
        "delta_adj": "{s:+d}% වෙනස",
        "search_placeholder": "භාණ්ඩයේ නමින් සොයන්න...",
        "sim_slider": "ඉල්ලුම වෙනස් වීම අත්හදා බලන්න (%)",
        "no_data_info": "ආරම්භ කිරීමට දකුණු පැත්තේ උඩ 'File Upload සහ සැකසුම්' click කර file එකක් දාන්න.",
        "empty_rec_warn": "පිරිසිදු කිරීමෙන් පසු වලංගු විකුණුම් දත්ත හමු නොවීය. කරුණාකර Date, Product, සහ Quantity තීරු ගැලපීම පරීක්ෂා කරන්න.",
        "err_read": "File එක කියවීමට නොහැකි විය",
        "err_process": "දත්ත සැකසීමේ දෝෂයකි",
        "breakdown_title": "සම්පූර්ණ වියදම් සහ තොග විස්තරය",
        "audit_title": "දත්ත පිරිසිදු කිරීමේ වාර්තාව",
        "audit_sub": "අනාවැකි සකස් කිරීමට පෙර ස්වයංක්‍රීයව නිවැරදි කළ දෝෂ",
        "audit_orig": "උඩුගත කළ මුළු පේළි ගණන",
        "audit_dup": "ඉවත් කළ අනුපිටපත් (Duplicates)",
        "audit_inv": "නිවැරදි කළ දින / ප්‍රමාණ දෝෂ",
        "audit_returns": "ගැලපූ ආපසු ගෙනා භාණ්ඩ (Returns)",
        "audit_stockouts": "නිවැරදි කළ තොග අවසන් දින",
        "audit_norm": "සම්මත කළ භාණ්ඩ නාමයන්",
        "audit_range": "දත්ත කාල පරාසය",
        "audit_prods": "විශ්ලේෂණය කළ භාණ්ඩ",
        "audit_daily": "දෛනික දත්ත පේළි ගණන",
        "raw_sample_title": "මුල් දත්ත නියැදිය (පළමු පේළි 20)",
        "status_labels": {
            "URGENT_ORDER": "හදිසි ඇණවුම්",
            "ORDER_SOON": "ළඟදීම ඇණවුම්",
            "FORECAST_ONLY": "අනාවැකිය පමණයි",
            "OVERSTOCK": "අතිරික්ත තොග",
            "NEW_ITEM": "නව භාණ්ඩ",
            "HEALTHY": "සමතුලිතයි",
        },
        "chat_title": "කඩේ තොග සහායක (AI Assistant)",
        "chat_sub": "ඔබේ තොග, වියදම්, සහ ඇණවුම් ගැන සිංහලෙන්, Singlish වලින්, හෝ English වලින් ඕනෑම ප්‍රශ්නයක් අහන්න.",
        "chat_clear": "Chat මකන්න",
        "chat_quota_badge": "මෙම සැසියේ ඉතිරි ප්‍රශ්න: {rem}/{max}",
        "chat_quota_reached": "මෙම සැසිය සඳහා ප්‍රශ්න සීමාව ({max}) අවසන් විය. අලුත් සැසියක් ආරම්භ කිරීමට පිටුව Refresh කරන්න.",
        "chat_quick_lbl": "ඉක්මන් ප්‍රශ්න (Click කර අහන්න)",
        "chat_placeholder": "සිංහලෙන්, Singlish වලින්, හෝ English වලින් ප්‍රශ්නය ලියන්න...",
        "chat_welcome": "ආයුබෝවන්! මම ඔබේ කඩේ දැනට ඇති තොග සහ ඉදිරි අනාවැකි දත්ත පරීක්ෂා කළා. ඉහළ තියෙන ඉක්මන් ප්‍රශ්නයක් click කරන්න, නැත්නම් ඔබට දැනගන්න ඕන දෙයක් පහළින් අහන්න.",
        "quick_prompts": [
            ("රු. 500,000කින් මුලින්ම ගත යුතු බඩු", "මගේ අතේ දැනට තියෙන්නේ රුපියල් 500,000යි. ඒ මුදලට මුලින්ම අනිවාර්යයෙන්ම ඇණවුම් කළ යුතු හදිසි භාණ්ඩ සහ ඒකක ගණන කියන්න."),
            ("අතිරික්ත තොග විකුණන්නේ කොහොමද?", "දැනට විකිණෙන්නේ නැතුව සල්ලි හිරවෙලා තියෙන අතිරික්ත භාණ්ඩ මොනවද? ඒවා ඉක්මනින් විකුණගන්න කරන්න පුළුවන් දේවල් කියන්න."),
            ("Supplier ට WhatsApp ඇණවුමක්", "මගේ හදිසි ඇණවුම් ලැයිස්තුව සැපයුම්කරුට (Supplier) කෙලින්ම WhatsApp කරන්න පුළුවන් විදිහට පිළිවෙළකට සිංහලෙන් message එකක් ලියලා දෙන්න."),
        ],
    },
}


def _get_gemini_api_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return str(st.secrets["GEMINI_API_KEY"])
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "")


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


def _prepare_export_df(df: pd.DataFrame, lang: str, forecast_days: int) -> pd.DataFrame:
    action_col = "action_en" if lang == "English" else "action_si"
    reason_col = "reason_en" if lang == "English" else "reason_si"
    rename_map = (
        {
            "product": "Product",
            "supplier": "Supplier",
            "current_stock": "Current Stock",
            "predicted_sales": f"{forecast_days}d Demand",
            "order_qty": "Order Qty",
            "unit_cost": "Unit Cost (LKR)",
            "unit_price": "Unit Price (LKR)",
            "est_order_cost_lkr": "Est. Cost (LKR)",
            action_col: "Action",
            reason_col: "Explanation",
        }
        if lang == "English"
        else {
            "product": "භාණ්ඩය",
            "supplier": "සැපයුම්කරු",
            "current_stock": "දැනට තොගය",
            "predicted_sales": f"දින {forecast_days} ඉල්ලුම",
            "order_qty": "ඇණවුම් ප්‍රමාණය",
            "unit_cost": "ඒකක ගැනුම් මිල (රු.)",
            "unit_price": "ඒකක මිල (රු.)",
            "est_order_cost_lkr": "ඇස්තමේන්තු වියදම (රු.)",
            action_col: "පියවර",
            reason_col: "විස්තරය",
        }
    )
    export_df = df.copy()
    if action_col in export_df.columns:
        export_df[action_col] = export_df[action_col].apply(_strip_leading_emoji)
    return export_df.rename(columns={k: v for k, v in rename_map.items() if k in export_df.columns})


def _df_to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Sheet1") -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
        ws = writer.sheets[sheet_name]
        for col_cells in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col_cells)
            ws.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 4, 12), 48)
    return buffer.getvalue()


def _df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


@st.cache_data(show_spinner=False)
def _render_table_pdf_bytes(df: pd.DataFrame, title: str, summary_txt: str) -> bytes | None:
    try:
        from weasyprint import HTML
    except Exception:
        return None

    pdf_df = df.head(200)
    headers_html = "".join(f"<th>{html.escape(str(col))}</th>" for col in pdf_df.columns)
    rows_html = ""
    for _, row in pdf_df.iterrows():
        cells = ""
        for val in row:
            if pd.isna(val):
                txt = "—"
            elif isinstance(val, float):
                txt = f"{val:,.0f}"
            elif isinstance(val, int):
                txt = f"{val:,}"
            else:
                txt = html.escape(str(val))
            cells += f"<td>{txt}</td>"
        rows_html += f"<tr>{cells}</tr>"

    html_doc = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
        @page {{ size: A4 landscape; margin: 14mm; }}
        body {{
            font-family: 'Noto Sans Sinhala', 'Noto Sans', Arial, sans-serif;
            color: #111827;
            font-size: 9.5pt;
        }}
        .header {{
            border-bottom: 2px solid #059669;
            padding-bottom: 8px;
            margin-bottom: 12px;
        }}
        .brand {{ font-size: 16pt; font-weight: 700; color: #059669; }}
        .title {{ font-size: 12pt; font-weight: 600; margin-top: 2px; }}
        .meta {{ font-size: 9pt; color: #4B5563; margin-top: 6px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
        th {{
            background-color: #0F172A;
            color: #FFFFFF;
            text-align: left;
            padding: 7px 8px;
            font-size: 8.5pt;
        }}
        td {{
            border-bottom: 1px solid #E5E7EB;
            padding: 6px 8px;
            vertical-align: top;
            font-size: 8.5pt;
        }}
        tr:nth-child(even) {{ background-color: #F9FAFB; }}
    </style>
    </head>
    <body>
        <div class="header">
            <div class="brand">{APP_NAME}</div>
            <div class="title">{html.escape(title)}</div>
            <div class="meta">{summary_txt}</div>
        </div>
        <table>
            <thead><tr>{headers_html}</tr></thead>
            <tbody>{rows_html}</tbody>
        </table>
    </body>
    </html>
    """
    return HTML(string=html_doc).write_pdf()


def _render_export_popover(
    export_df: pd.DataFrame,
    pdf_title: str,
    pdf_summary: str,
    file_prefix: str,
    sheet_name: str,
    btn_label: str,
    lang: str,
    key_prefix: str,
):
    if export_df.empty:
        return
    with st.popover(btn_label, use_container_width=True):
        pdf_bytes = _render_table_pdf_bytes(export_df, pdf_title, pdf_summary)
        if pdf_bytes:
            st.download_button(
                label="PDF (.pdf)" if lang == "English" else "PDF වාර්තාව (.pdf)",
                data=pdf_bytes,
                file_name=f"{file_prefix}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
                key=f"{key_prefix}_pdf",
            )
        st.download_button(
            label="Excel (.xlsx)",
            data=_df_to_excel_bytes(export_df, sheet_name=sheet_name),
            file_name=f"{file_prefix}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key=f"{key_prefix}_xlsx",
        )
        st.download_button(
            label="CSV (.csv)",
            data=_df_to_csv_bytes(export_df),
            file_name=f"{file_prefix}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"{key_prefix}_csv",
        )


def _create_blank_template() -> bytes:
    sample = pd.DataFrame([
        {
            "Sale Date": "2026-10-01",
            "Item Name": "Sunlight Soap 100g",
            "Qty Sold": 12,
            "Current Stock": 80,
            "Unit Price (LKR)": 160,
            "Supplier": "Unilever Distributors",
            "Shelf Life (Days)": 365,
        },
        {
            "Sale Date": "2026-10-02",
            "Item Name": "Ambewela Fresh Milk 1L",
            "Qty Sold": 9,
            "Current Stock": 18,
            "Unit Price (LKR)": 590,
            "Supplier": "Ambewela Dairy",
            "Shelf Life (Days)": 7,
        },
    ])
    return _df_to_excel_bytes(sample, sheet_name="Sales_Template")


def _format_whatsapp_po(
    po_df: pd.DataFrame,
    lang: str,
    forecast_days: int,
    supplier_name: str | None = None,
) -> str:
    if po_df.empty:
        return "No items currently require ordering." if lang == "English" else "දැනට ඇණවුම් කිරීමට අවශ්‍ය භාණ්ඩ නොමැත."
    sup_suffix = f" ({supplier_name})" if supplier_name else ""
    header = (
        f"*Purchase Order{sup_suffix} — {forecast_days}-Day Plan ({APP_NAME})*"
        if lang == "English"
        else f"*භාණ්ඩ ඇණවුම{sup_suffix} — දින {forecast_days} සැලසුම ({APP_NAME})*"
    )
    lines = [header, ""]
    for idx, r in enumerate(po_df.itertuples(), start=1):
        lines.append(f"{idx}. {r.product} — {int(r.order_qty):,} units")
    total_cost = float(po_df["est_order_cost_lkr"].sum())
    if total_cost > 0:
        lines.append("")
        lines.append(
            f"Est. Total: LKR {total_cost:,.0f}"
            if lang == "English"
            else f"ඇස්තමේන්තු මුළු වියදම: රු. {total_cost:,.0f}"
        )
    return "\n".join(lines)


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
    remove_duplicates: bool = True,
    adjust_stockouts: bool = True,
):
    daily_df, meta_df, audit_report = clean_sales_data(
        raw_df,
        column_map=column_map,
        top_n_products=top_n_products,
        remove_duplicates=remove_duplicates,
        adjust_stockouts=adjust_stockouts,
    )
    forecasts = (
        forecast_all_products(
            daily_df,
            forecast_days=forecast_days,
            evaluate_accuracy=evaluate_accuracy,
            max_workers=2,
        )
        if not daily_df.empty
        else {}
    )
    return daily_df, meta_df, audit_report, forecasts


def build_forecast_chart(product_name: str, fc_result: dict, lang: str, demand_shift_pct: int = 0) -> go.Figure:
    chart_df = fc_result["forecast_df"]
    fig = go.Figure()

    if fc_result["status"] == "insufficient_data":
        chart_df = chart_df.loc[:, ~chart_df.columns.duplicated()].copy()
        chart_df = chart_df.reset_index(drop=True)
        fig.add_trace(go.Bar(
            x=chart_df["ds"], y=chart_df["actual"],
            name="Actual Sales" if lang == "English" else "සැබෑ විකුණුම්",
            marker_color="#10B981",
        ))
        fig.update_layout(
            dragmode=False,
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#9CA3AF", size=11), height=300,
            margin=dict(l=10, r=10, t=24, b=24),
            xaxis=dict(fixedrange=True),
            yaxis=dict(fixedrange=True),
        )
        return fig

    last_actual_date = chart_df.loc[chart_df["actual"].notna(), "ds"].max()
    display_start = last_actual_date - pd.Timedelta(days=45)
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
        fill="toself", fillcolor="rgba(16, 185, 129, 0.16)",
        line=dict(color="rgba(255,255,255,0)"), hoverinfo="skip",
        name="Range" if lang == "English" else "පරාසය",
    ))
    fig.add_trace(go.Scatter(
        x=past_part["ds"], y=past_part["actual"], mode="lines+markers",
        name="Actual" if lang == "English" else "සැබෑ",
        line=dict(color="#E5E7EB", width=1.8), marker=dict(size=3.8, color="#22D3EE"),
    ))
    fc_label = "Forecast" if lang == "English" else "අනාවැකිය"
    if demand_shift_pct != 0:
        fc_label += f" ({demand_shift_pct:+d}%)"
    fig.add_trace(go.Scatter(
        x=future_part["ds"], y=sim_yhat, mode="lines",
        name=fc_label, line=dict(color="#10B981", width=2.8, dash="dash"),
    ))
    fig.add_vline(x=last_actual_date, line_width=1, line_dash="dot", line_color="#6B7280")

    fig.update_layout(
        hovermode="x unified",
        dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#9CA3AF", size=11), height=300,
        margin=dict(l=8, r=8, t=34, b=16),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color="#D1D5DB")),
        yaxis=dict(
            title="Units/day" if lang == "English" else "ඒකක",
            gridcolor="rgba(55,65,81,0.45)",
            zerolinecolor="#374151",
            fixedrange=True,
        ),
        xaxis=dict(gridcolor="rgba(55,65,81,0.25)", fixedrange=True),
    )
    return fig


def build_stock_vs_demand_chart(rec_df: pd.DataFrame, forecast_days: int, lang: str, has_stock: bool) -> go.Figure:
    top_df = rec_df.nlargest(15, "predicted_sales").sort_values("predicted_sales", ascending=True)
    fig = go.Figure()
    if has_stock:
        fig.add_trace(go.Bar(
            name="On Hand" if lang == "English" else "දැනට තොගය",
            y=top_df["product"], x=top_df["current_stock"], orientation="h",
            marker_color="#4B5563",
        ))
    fig.add_trace(go.Bar(
        name=f"Next {forecast_days}d Demand" if lang == "English" else f"දින {forecast_days} ඉල්ලුම",
        y=top_df["product"], x=top_df["predicted_sales"], orientation="h",
        marker_color="#10B981",
    ))
    fig.update_layout(
        barmode="group",
        dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#9CA3AF", size=12), height=390,
        margin=dict(l=12, r=16, t=36, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color="#D1D5DB")),
        xaxis=dict(gridcolor="rgba(55,65,81,0.45)", zerolinecolor="#374151", fixedrange=True),
        yaxis=dict(fixedrange=True),
    )
    return fig


def build_budget_donut_chart(rec_df: pd.DataFrame, lang: str) -> go.Figure:
    order_df = rec_df[rec_df["est_order_cost_lkr"] > 0].nlargest(10, "est_order_cost_lkr")
    fig = go.Figure()
    if order_df.empty:
        msg = "No unit price data" if lang == "English" else "ඒකක මිල දත්ත නොමැත"
        fig.add_annotation(text=msg, showarrow=False, font=dict(size=13, color="#9CA3AF"))
    else:
        fig.add_trace(go.Pie(
            labels=order_df["product"], values=order_df["est_order_cost_lkr"], hole=0.62,
            marker=dict(
                colors=["#10B981", "#06B6D4", "#F59E0B", "#8B5CF6", "#34D399", "#22D3EE", "#FB7185", "#60A5FA"],
                line=dict(color="#111827", width=2),
            ),
            textinfo="percent", textfont=dict(color="#FFFFFF", size=11),
            hovertemplate="<b>%{label}</b><br>%{value:,.0f} (%{percent})<extra></extra>",
        ))
    fig.update_layout(
        dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#9CA3AF", size=12), height=390,
        margin=dict(l=16, r=16, t=20, b=24),
        legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5, font=dict(color="#D1D5DB")),
    )
    return fig


demo_path = Path(__file__).resolve().parent / "data" / "lanka_shop_messy_sales.xlsx"

if "lang" not in st.session_state:
    st.session_state.lang = "English"
if "active_view" not in st.session_state:
    st.session_state.active_view = "workbench"
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []
if "chat_turns_used" not in st.session_state:
    st.session_state.chat_turns_used = 0
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
if "persisted_raw_df" not in st.session_state:
    st.session_state.persisted_raw_df = None
if "last_uploaded_sig" not in st.session_state:
    st.session_state.last_uploaded_sig = None
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0
if "use_demo_toggle" not in st.session_state:
    st.session_state.use_demo_toggle = demo_path.exists()


def _reset_all_data():
    st.session_state.persisted_raw_df = None
    st.session_state.last_uploaded_sig = None
    st.session_state.use_demo_toggle = False
    st.session_state.uploader_key += 1
    st.session_state.chat_messages = []
    st.session_state.pending_prompt = None


top_brand, top_spacer, top_actions = st.columns([2.2, 0.8, 1.6], vertical_alignment="center")

with top_actions:
    act_c1, act_c2 = st.columns([1.35, 0.75], vertical_alignment="center")
    with act_c2:
        lang_choice = st.selectbox("lang", ["English", "සිංහල"], label_visibility="collapsed", key="lang")
    t = TEXT[lang_choice]

    with act_c1:
        with st.popover(t["settings_btn"], use_container_width=True):
            use_demo = st.toggle(t["use_demo"], key="use_demo_toggle")
            uploaded_file = st.file_uploader(
                t["upload_label"],
                type=["xlsx", "xls", "csv"],
                key=f"sales_uploader_{st.session_state.uploader_key}",
            )
            append_mode = st.checkbox(t["append_mode"], value=False)
            if st.session_state.persisted_raw_df is not None:
                st.button(
                    t["clear_uploaded"],
                    use_container_width=True,
                    on_click=_reset_all_data,
                    key="popover_clear_btn",
                )
            st.download_button(
                label=t["download_template"],
                data=_create_blank_template(),
                file_name="shop_sales_template.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
            st.divider()
            top_n_choice = st.selectbox(t["top_n_label"], [15, 20, 30, 50, 100, "All"], index=1)
            if top_n_choice == "All":
                st.caption(f"⚠️ {t['top_n_all_warn']}")
            top_n_products = None if isinstance(top_n_choice, str) else int(top_n_choice)
            forecast_days = st.select_slider(t["forecast_days"], options=[30, 60, 90], value=30)
            safety_stock_pct = st.slider(t["safety_stock"], min_value=0, max_value=40, value=15, step=5)
            lead_time_days = st.slider(t["lead_time"], min_value=0, max_value=14, value=3, step=1)
            pack_size = st.selectbox(t["pack_size"], [1, 5, 10, 12, 24], index=0)
            profit_margin_pct = st.slider(
                t["profit_margin"], min_value=0, max_value=50, value=0, step=5, help=t["profit_margin_help"]
            )
            perishable_max_days = st.selectbox(
                t["perishable_cap"],
                options=[0, 3, 5, 7, 10, 14],
                index=3,
                format_func=lambda x: (
                    ("Off" if lang_choice == "English" else "අක්‍රීයයි")
                    if x == 0
                    else (f"{x} days" if lang_choice == "English" else f"දින {x}")
                ),
                help=t["perishable_cap_help"],
            )
            remove_duplicates = st.toggle(t["remove_dups"], value=True, help=t["remove_dups_help"])
            adjust_stockouts = st.toggle(t["adjust_stockouts"], value=True, help=t["adjust_stockouts_help"])
            evaluate_accuracy = st.toggle(t["eval_acc"], value=False)

            col_map_placeholder = st.container()

if uploaded_file is not None:
    sig = f"{uploaded_file.name}:{uploaded_file.size}"
    if sig != st.session_state.last_uploaded_sig:
        try:
            new_df = load_cached_file(uploaded_file.getvalue(), uploaded_file.name)
            if append_mode and st.session_state.persisted_raw_df is not None:
                st.session_state.persisted_raw_df = pd.concat(
                    [st.session_state.persisted_raw_df, new_df], ignore_index=True
                )
            else:
                st.session_state.persisted_raw_df = new_df
            st.session_state.last_uploaded_sig = sig
        except Exception as e:
            st.error(f"{t['err_read']}: {e}")
elif not append_mode and st.session_state.persisted_raw_df is not None:
    st.session_state.persisted_raw_df = None
    st.session_state.last_uploaded_sig = None
    st.session_state.chat_messages = []
    st.session_state.pending_prompt = None

raw_df = None
if st.session_state.persisted_raw_df is not None and not use_demo:
    raw_df = st.session_state.persisted_raw_df
elif use_demo and demo_path.exists():
    raw_df = load_cached_file(demo_path.read_bytes(), demo_path.name)
elif st.session_state.persisted_raw_df is not None:
    raw_df = st.session_state.persisted_raw_df

with top_brand:
    st.markdown(
        f'<div class="brand-lockup">'
        f'<div class="brand-logo">{LOGO_SVG}</div>'
        f'<div class="brand-text-wrap">'
        f'<div class="brand-title-line"><span class="brand-name">{APP_NAME}</span></div>'
        f'<div class="brand-subtitle">{t["brand_topic"]}</div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

st.markdown('<div class="top-divider"></div>', unsafe_allow_html=True)

n1, n2, n3, n4, n_spacer, n_reset = st.columns([1.15, 1.15, 1.0, 1.1, 0.65, 0.95])
with n1:
    if st.button(
        t["nav_workbench"],
        type="primary" if st.session_state.active_view == "workbench" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_view = "workbench"
        st.rerun()
with n2:
    if st.button(
        t["nav_analytics"],
        type="primary" if st.session_state.active_view == "analytics" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_view = "analytics"
        st.rerun()
with n3:
    if st.button(
        t["nav_audit"],
        type="primary" if st.session_state.active_view == "audit" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_view = "audit"
        st.rerun()
with n4:
    if st.button(
        t["nav_assistant"],
        type="primary" if st.session_state.active_view == "assistant" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_view = "assistant"
        st.rerun()
with n_reset:
    if raw_df is not None:
        st.button(
            t["reset_data_btn"],
            use_container_width=True,
            on_click=_reset_all_data,
            key="nav_clear_data_btn",
        )

if raw_df is None:
    st.info(t["no_data_info"])
    st.stop()

cols = list(raw_df.columns)
with col_map_placeholder:
    with st.expander(t["col_map_header"], expanded=(uploaded_file is not None)):
        col_date = st.selectbox(t["col_date"], cols, index=_guess_column_index(cols, ["date", "day", "time", "invoice"], 0))
        col_prod = st.selectbox(t["col_prod"], cols, index=_guess_column_index(cols, ["item", "product", "desc", "sub-category", "sku", "name"], 1))
        col_qty = st.selectbox(t["col_qty"], cols, index=_guess_column_index(cols, ["qty", "quantity", "sales", "sold", "units"], 2))
        stock_options = [t["opt_none_forecast"]] + cols
        col_stock = st.selectbox(t["col_stock"], stock_options, index=_guess_optional_index(cols, ["stock", "inventory", "balance", "on_hand"]))
        price_options = [t["opt_none"]] + cols
        col_price = st.selectbox(t["col_price"], price_options, index=_guess_optional_index(cols, ["price", "cost", "lkr", "rate"]))
        sup_options = [t["opt_none"]] + cols
        col_supplier = st.selectbox(t["col_supplier"], sup_options, index=_guess_optional_index(cols, ["supplier", "vendor", "distributor", "brand"]))
        shelf_options = [t["opt_none"]] + cols
        col_shelf = st.selectbox(t["col_shelf_life"], shelf_options, index=_guess_optional_index(cols, ["shelf", "expiry", "expire", "perishable"]))

    column_map = {
        "date": col_date,
        "product": col_prod,
        "quantity": col_qty,
        "current_stock": None if col_stock == t["opt_none_forecast"] else col_stock,
        "unit_price": None if col_price == t["opt_none"] else col_price,
        "supplier": None if col_supplier == t["opt_none"] else col_supplier,
        "shelf_life": None if col_shelf == t["opt_none"] else col_shelf,
    }

try:
    spinner_msg = "Updating demand projections..." if lang_choice == "English" else "ඉල්ලුම් අනාවැකි යාවත්කාලීන වෙමින්..."
    with st.spinner(spinner_msg):
        daily_df, meta_df, audit_report, forecasts = run_cached_pipeline(
            raw_df,
            column_map,
            top_n_products,
            forecast_days,
            evaluate_accuracy,
            remove_duplicates,
            adjust_stockouts,
        )
    has_stock = audit_report["has_stock_data"]
    has_supplier = audit_report["has_supplier_data"]
    rec_df = generate_recommendations(
        meta_df,
        forecasts,
        safety_stock_pct=safety_stock_pct,
        forecast_days=forecast_days,
        has_stock_data=has_stock,
        lead_time_days=lead_time_days,
        pack_size=pack_size,
        profit_margin_pct=profit_margin_pct,
        perishable_max_days=perishable_max_days,
    )
except Exception as e:
    st.error(f"{t['err_process']}: {e}")
    st.stop()

if rec_df.empty:
    st.warning(t["empty_rec_warn"])
    st.stop()

action_col = "action_en" if lang_choice == "English" else "action_si"
reason_col = "reason_en" if lang_choice == "English" else "reason_si"
today_str = pd.Timestamp.now().strftime("%Y-%m-%d")

urgent_count = int((rec_df["status_code"] == "URGENT_ORDER").sum())
overstock_count = int((rec_df["status_code"] == "OVERSTOCK").sum())
total_order_units = int(rec_df["order_qty"].sum())
total_order_budget = float(rec_df["est_order_cost_lkr"].sum())

urgent_note = f'<span class="badge-red">{t["badge_urgent"]}</span>' if (has_stock and urgent_count > 0) else f'<span class="ledger-hint">{t["badge_clear"]}</span>'
over_note = f'<span class="badge-amber">{t["badge_over"]}</span>' if (has_stock and overstock_count > 0) else f'<span class="ledger-hint">{t["badge_balanced"]}</span>'
plan_note = t["badge_plan"].format(d=forecast_days)
budget_hint = t["badge_lkr_wholesale"] if profit_margin_pct > 0 else t["badge_lkr"]

st.markdown(
    f'<div class="ledger-bar">'
    f'<div class="ledger-cell"><div class="ledger-head"><span class="ledger-label">{t["kpi_urgent"]}</span>{ICON_ALERT}</div>'
    f'<div class="ledger-main"><span class="ledger-val">{urgent_count if has_stock else "—"}</span>{urgent_note}</div></div>'
    f'<div class="ledger-cell"><div class="ledger-head"><span class="ledger-label">{t["kpi_units"]}</span>{ICON_BOX}</div>'
    f'<div class="ledger-main"><span class="ledger-val">{total_order_units:,}</span><span class="badge-teal">{plan_note}</span></div></div>'
    f'<div class="ledger-cell"><div class="ledger-head"><span class="ledger-label">{t["kpi_budget"]}</span>{ICON_WALLET}</div>'
    f'<div class="ledger-main"><span class="ledger-val">{f"{total_order_budget:,.0f}" if total_order_budget > 0 else "—"}</span><span class="ledger-hint">{budget_hint}</span></div></div>'
    f'<div class="ledger-cell"><div class="ledger-head"><span class="ledger-label">{t["kpi_overstock"]}</span>{ICON_TREND_DOWN}</div>'
    f'<div class="ledger-main"><span class="ledger-val">{overstock_count if has_stock else "—"}</span>{over_note}</div></div>'
    f'</div>',
    unsafe_allow_html=True,
)

if st.session_state.active_view == "workbench":
    left_pane, right_pane = st.columns([1.35, 1.0], gap="medium")

    with left_pane:
        with st.container(border=True):
            # Optional Supplier filter (scopes Queue, Export PO, and WhatsApp PO together)
            selected_supplier = None
            if has_supplier:
                suppliers = sorted(rec_df["supplier"].dropna().unique().tolist())
                if len(suppliers) > 1:
                    sup_choice = st.selectbox(
                        "supplier_filter",
                        options=[t["supplier_filter_all"]] + suppliers,
                        label_visibility="collapsed",
                    )
                    if sup_choice != t["supplier_filter_all"]:
                        selected_supplier = sup_choice

            scoped_rec_df = (
                rec_df[rec_df["supplier"] == selected_supplier].copy()
                if selected_supplier
                else rec_df.copy()
            )

            h_l, h_r = st.columns([1.5, 0.9], vertical_alignment="center")
            with h_l:
                st.markdown(
                    f'<div class="pane-title">{t["list_title"]}</div>'
                    f'<div class="pane-sub">{t["list_hint"]}</div>',
                    unsafe_allow_html=True,
                )

            po_cols = ["product", "current_stock", "predicted_sales", "order_qty", "unit_cost", "est_order_cost_lkr", action_col, reason_col]
            if has_supplier:
                po_cols.insert(1, "supplier")
            po_df = scoped_rec_df[scoped_rec_df["order_qty"] > 0][po_cols].copy()

            with h_r:
                if not po_df.empty:
                    po_clean = _prepare_export_df(po_df, lang_choice, forecast_days)
                    sup_tag = f" — {selected_supplier}" if selected_supplier else ""
                    po_title = (
                        f"Purchase Order Plan ({forecast_days} Days){sup_tag}"
                        if lang_choice == "English"
                        else f"භාණ්ඩ ඇණවුම් සැලසුම (දින {forecast_days}){sup_tag}"
                    )
                    po_summary = (
                        f"Generated: {today_str} &nbsp;|&nbsp; Items: {len(po_df)} &nbsp;|&nbsp; "
                        f"Total Units: {int(po_df['order_qty'].sum()):,} &nbsp;|&nbsp; Est. Total: LKR {float(po_df['est_order_cost_lkr'].sum()):,.0f}"
                        if lang_choice == "English"
                        else f"දිනය: {today_str} &nbsp;|&nbsp; භාණ්ඩ: {len(po_df)} &nbsp;|&nbsp; "
                        f"මුළු ඒකක: {int(po_df['order_qty'].sum()):,} &nbsp;|&nbsp; ඇස්තමේන්තු වියදම: රු. {float(po_df['est_order_cost_lkr'].sum()):,.0f}"
                    )
                    safe_sup_slug = re.sub(r"[^A-Za-z0-9]+", "_", selected_supplier).strip("_") if selected_supplier else ""
                    file_prefix = f"StockPulse_PO_{safe_sup_slug}_{forecast_days}d" if safe_sup_slug else f"StockPulse_PO_{forecast_days}days"
                    _render_export_popover(
                        po_clean,
                        po_title,
                        po_summary,
                        file_prefix,
                        "Purchase_Order",
                        t["export_btn"],
                        lang_choice,
                        "po",
                    )

            if audit_report["total_unique_products"] > audit_report["unique_products"]:
                st.caption(
                    t["partial_catalog_note"].format(
                        shown=audit_report["unique_products"],
                        total=audit_report["total_unique_products"],
                    )
                )

            st.markdown('<div style="height: 8px;"></div>', unsafe_allow_html=True)

            fc1, fc2 = st.columns([1.05, 1.45])
            with fc1:
                search_q = st.text_input("search", placeholder=t["search_placeholder"], label_visibility="collapsed")
            with fc2:
                status_labels = t["status_labels"]
                avail_st = scoped_rec_df["status_code"].unique().tolist()
                sel_st = st.multiselect(
                    "status",
                    options=avail_st,
                    default=avail_st,
                    format_func=lambda x: status_labels.get(x, x),
                    label_visibility="collapsed",
                )

            filt_df = scoped_rec_df[scoped_rec_df["status_code"].isin(sel_st)].copy()
            if search_q.strip():
                filt_df = filt_df[filt_df["product"].str.contains(search_q.strip(), case=False, na=False)]

            filt_df[action_col] = filt_df[action_col].apply(_strip_leading_emoji)
            filt_df = filt_df.reset_index(drop=True)

            disp_cols = ["product", action_col, "predicted_sales", "order_qty"]
            if has_stock:
                disp_cols.insert(2, "current_stock")
                disp_cols.append("days_of_stock_left")
            if evaluate_accuracy:
                disp_cols.append("wape_pct")

            event = st.dataframe(
                filt_df[disp_cols],
                use_container_width=True,
                hide_index=True,
                height=430,
                on_select="rerun",
                selection_mode="single-row",
                column_config={
                    "product": st.column_config.TextColumn("Product" if lang_choice == "English" else "භාණ්ඩය", width="medium"),
                    action_col: st.column_config.TextColumn("Action" if lang_choice == "English" else "පියවර", width="medium"),
                    "current_stock": st.column_config.NumberColumn("Stock" if lang_choice == "English" else "තොගය", format="%d", width="small"),
                    "predicted_sales": st.column_config.NumberColumn(f"{forecast_days}d", format="%d", width="small"),
                    "order_qty": st.column_config.NumberColumn("Order" if lang_choice == "English" else "ඇණවුම", format="%d", width="small"),
                    "days_of_stock_left": st.column_config.ProgressColumn("Cover" if lang_choice == "English" else "දින", format="%.0f d", min_value=0, max_value=60, width="small"),
                    "wape_pct": st.column_config.NumberColumn("Err %", format="%.1f%%", width="small"),
                },
            )

            with st.expander(t["wa_po_title"], expanded=False):
                st.code(
                    _format_whatsapp_po(po_df, lang_choice, forecast_days, supplier_name=selected_supplier),
                    language="markdown",
                )

    selected_rows = event.selection.rows if hasattr(event, "selection") else []
    if not filt_df.empty:
        sel_idx = selected_rows[0] if selected_rows and selected_rows[0] < len(filt_df) else 0
        selected_prod = filt_df.iloc[sel_idx]["product"]
    else:
        selected_prod = rec_df.iloc[0]["product"]

    with right_pane:
        with st.container(border=True):
            st.markdown(f'<div class="pane-title" style="margin-bottom:0.65rem;">{t["insp_title"]}</div>', unsafe_allow_html=True)

            prod_row = rec_df[rec_df["product"] == selected_prod].iloc[0]
            fc_res = forecasts[selected_prod]

            banner_cls = "inspector-banner"
            if prod_row["status_code"] == "URGENT_ORDER":
                banner_cls += " inspector-banner-urgent"
            elif prod_row["status_code"] == "OVERSTOCK":
                banner_cls += " inspector-banner-warn"

            st.markdown(
                f'<div class="{banner_cls}">'
                f'<div class="insp-prod">{selected_prod}</div>'
                f'<div class="insp-action">{_strip_leading_emoji(prod_row[action_col])}</div>'
                f'<div class="insp-reason">{prod_row[reason_col]}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            demand_shift = st.slider(t["sim_slider"], min_value=-30, max_value=50, value=0, step=5)

            curr_stk_val = int(prod_row["current_stock"]) if pd.notna(prod_row["current_stock"]) else 0
            eff_days = int(prod_row["effective_horizon_days"])
            sim_pred = int(round(prod_row["predicted_sales"] * (1 + demand_shift / 100.0)))
            daily_sim_rate = (prod_row["predicted_sales"] / max(1, forecast_days)) * (1 + demand_shift / 100.0)
            sim_eff_demand = daily_sim_rate * eff_days
            sim_lead = daily_sim_rate * max(0, lead_time_days)
            sim_safety = sim_eff_demand * (safety_stock_pct / 100.0)
            raw_sim_order = max(0, math.ceil((sim_eff_demand + sim_lead + sim_safety) - curr_stk_val)) if has_stock else max(0, math.ceil(sim_eff_demand + sim_lead + sim_safety))
            sim_order = int(math.ceil(raw_sim_order / pack_size) * pack_size) if (raw_sim_order > 0 and pack_size > 1) else raw_sim_order
            sim_cost = sim_order * float(prod_row["unit_cost"])

            order_diff = sim_order - int(prod_row["order_qty"])
            diff_txt = t["delta_vs_base"].format(d=order_diff) if demand_shift != 0 else t["delta_trend"].format(t=prod_row["trend_change_pct"])
            adj_txt = t["delta_adj"].format(s=demand_shift)

            st.markdown(
                f'<div class="mini-stats">'
                f'<div class="mini-box"><div class="mini-lbl">{t["mini_demand"].format(d=forecast_days)}</div><div class="mini-val">{sim_pred:,}</div><div class="mini-delta">{adj_txt}</div></div>'
                f'<div class="mini-box"><div class="mini-lbl">{t["mini_order"]}</div><div class="mini-val">{sim_order:,}</div><div class="mini-delta">{diff_txt}</div></div>'
                f'<div class="mini-box"><div class="mini-lbl">{t["mini_cost"]}</div><div class="mini-val">{f"{sim_cost:,.0f}" if sim_cost > 0 else "—"}</div><div class="mini-delta">LKR</div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            st.plotly_chart(
                build_forecast_chart(selected_prod, fc_res, lang_choice, demand_shift_pct=demand_shift),
                use_container_width=True,
                config={"displayModeBar": False},
            )

elif st.session_state.active_view == "analytics":
    c1, c2 = st.columns([1.35, 1], gap="medium")
    with c1:
        with st.container(border=True):
            chart_title = (
                ("Stock vs. Projected Demand" if has_stock else f"Projected Demand ({forecast_days}d)")
                if lang_choice == "English"
                else ("දැනට තොගය සහ අපේක්ෂිත ඉල්ලුම" if has_stock else f"දින {forecast_days} අපේක්ෂිත ඉල්ලුම")
            )
            st.markdown(f'<div class="pane-title" style="margin-bottom:0.4rem;">{chart_title}</div>', unsafe_allow_html=True)
            st.plotly_chart(
                build_stock_vs_demand_chart(rec_df, forecast_days, lang_choice, has_stock),
                use_container_width=True,
                config={"displayModeBar": False},
            )
    with c2:
        with st.container(border=True):
            donut_title = "Order Budget Share" if lang_choice == "English" else "ඇණවුම් වියදම් බෙදීම"
            st.markdown(f'<div class="pane-title" style="margin-bottom:0.4rem;">{donut_title}</div>', unsafe_allow_html=True)
            st.plotly_chart(
                build_budget_donut_chart(rec_df, lang_choice),
                use_container_width=True,
                config={"displayModeBar": False},
            )

    with st.container(border=True):
        bd_cols = ["product", action_col, "current_stock", "predicted_sales", "order_qty", "est_order_cost_lkr", reason_col]
        if has_supplier:
            bd_cols.insert(1, "supplier")
        full_df = rec_df[bd_cols].copy()
        full_df[action_col] = full_df[action_col].apply(_strip_leading_emoji)

        b_l, b_r = st.columns([4.2, 0.9], vertical_alignment="center")
        with b_l:
            st.markdown(f'<div class="pane-title">{t["breakdown_title"]}</div>', unsafe_allow_html=True)
        with b_r:
            bd_clean = _prepare_export_df(full_df, lang_choice, forecast_days)
            bd_summary = (
                f"Generated: {today_str} &nbsp;|&nbsp; Products: {len(full_df)} &nbsp;|&nbsp; Est. Budget: LKR {total_order_budget:,.0f}"
                if lang_choice == "English"
                else f"දිනය: {today_str} &nbsp;|&nbsp; භාණ්ඩ: {len(full_df)} &nbsp;|&nbsp; ඇස්තමේන්තු වියදම: රු. {total_order_budget:,.0f}"
            )
            _render_export_popover(
                bd_clean,
                t["breakdown_title"],
                bd_summary,
                f"StockPulse_Breakdown_{forecast_days}days",
                "Cost_Breakdown",
                t["export_table_btn"],
                lang_choice,
                "breakdown",
            )

        st.markdown('<div style="height: 8px;"></div>', unsafe_allow_html=True)
        st.dataframe(
            full_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "product": "Product" if lang_choice == "English" else "භාණ්ඩය",
                "supplier": "Supplier" if lang_choice == "English" else "සැපයුම්කරු",
                action_col: "Recommendation" if lang_choice == "English" else "නිර්දේශය",
                "current_stock": st.column_config.NumberColumn("On Hand" if lang_choice == "English" else "දැනට තොගය", format="%d"),
                "predicted_sales": st.column_config.NumberColumn(f"{forecast_days}d Demand" if lang_choice == "English" else f"දින {forecast_days} ඉල්ලුම", format="%d"),
                "order_qty": st.column_config.NumberColumn("Order Qty" if lang_choice == "English" else "ඇණවුම", format="%d"),
                "est_order_cost_lkr": st.column_config.NumberColumn("Est. Cost (LKR)" if lang_choice == "English" else "වියදම (LKR)", format="%,.0f"),
                reason_col: "Explanation" if lang_choice == "English" else "විස්තරය",
            },
        )

elif st.session_state.active_view == "audit":
    a_left, a_right = st.columns([1, 1.6], gap="medium")
    with a_left:
        with st.container(border=True):
            st.markdown(
                f'<div class="pane-title">{t["audit_title"]}</div>'
                f'<div class="pane-sub" style="margin-bottom:0.85rem;">{t["audit_sub"]}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="audit-row"><span class="audit-k">{t["audit_orig"]}</span><span class="audit-v">{audit_report["original_rows"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_dup"]}</span><span class="audit-v">{audit_report["duplicates_removed"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_inv"]}</span><span class="audit-v">{audit_report["invalid_dates_removed"] + audit_report["invalid_qty_removed"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_returns"]}</span><span class="audit-v">{audit_report["returns_processed"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_stockouts"]}</span><span class="audit-v">{audit_report["stockout_days_adjusted"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_norm"]}</span><span class="audit-v">{audit_report["merged_name_variants"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_range"]}</span><span class="audit-v">{audit_report["date_range_start"]} → {audit_report["date_range_end"]}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_prods"]}</span><span class="audit-v">{audit_report["unique_products"]} / {audit_report["total_unique_products"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_daily"]}</span><span class="audit-v">{audit_report["final_daily_rows"]:,}</span></div>',
                unsafe_allow_html=True,
            )
    with a_right:
        with st.container(border=True):
            raw_sample_df = raw_df.head(20)
            r_l, r_r = st.columns([3.4, 1.0], vertical_alignment="center")
            with r_l:
                st.markdown(f'<div class="pane-title">{t["raw_sample_title"]}</div>', unsafe_allow_html=True)
            with r_r:
                raw_summary = (
                    f"Generated: {today_str} &nbsp;|&nbsp; Showing first 20 of {len(raw_df):,} rows"
                    if lang_choice == "English"
                    else f"දිනය: {today_str} &nbsp;|&nbsp; මුළු පේළි {len(raw_df):,}න් පළමු පේළි 20"
                )
                _render_export_popover(
                    raw_sample_df,
                    t["raw_sample_title"],
                    raw_summary,
                    "StockPulse_Raw_Sample",
                    "Raw_Sample",
                    t["export_table_btn"],
                    lang_choice,
                    "raw_sample",
                )
            st.markdown('<div style="height: 8px;"></div>', unsafe_allow_html=True)
            st.dataframe(raw_sample_df, use_container_width=True, height=380)

else:
    api_key = _get_gemini_api_key()
    remaining_turns = max(0, MAX_CHAT_TURNS - st.session_state.chat_turns_used)

    with st.container(border=True):
        ch_head, ch_btn = st.columns([4.5, 1.0], vertical_alignment="center")
        with ch_head:
            quota_txt = t["chat_quota_badge"].format(rem=remaining_turns, max=MAX_CHAT_TURNS)
            st.markdown(
                f'<div class="pane-title">{t["chat_title"]}</div>'
                f'<div class="pane-sub">{t["chat_sub"]} &nbsp;·&nbsp; <span style="color:#34D399;">{quota_txt}</span></div>',
                unsafe_allow_html=True,
            )
        with ch_btn:
            if st.button(t["chat_clear"], use_container_width=True):
                st.session_state.chat_messages = []
                st.session_state.pending_prompt = None
                st.rerun()

        st.markdown(f'<div class="quick-lbl">{t["chat_quick_lbl"]}</div>', unsafe_allow_html=True)
        q_cols = st.columns(3, gap="small")
        for idx, (btn_label, full_prompt) in enumerate(t["quick_prompts"]):
            with q_cols[idx]:
                if st.button(btn_label, key=f"qp_{idx}", use_container_width=True, disabled=(remaining_turns == 0)):
                    st.session_state.pending_prompt = full_prompt
                    st.rerun()

        st.markdown('<div style="height: 10px;"></div>', unsafe_allow_html=True)

        chat_box = st.container(height=420, border=False)
        with chat_box:
            if not st.session_state.chat_messages:
                with st.chat_message("assistant"):
                    st.markdown(t["chat_welcome"])
            else:
                for msg in st.session_state.chat_messages:
                    with st.chat_message(msg["role"]):
                        st.markdown(msg["content"])
                components.html(
                    """
                    <script>
                    const containers = window.parent.document.querySelectorAll('[data-testid="stVerticalBlock"]');
                    containers.forEach(c => {
                        if (c.scrollHeight > c.clientHeight && c.clientHeight >= 350 && c.clientHeight <= 500) {
                            c.scrollTop = c.scrollHeight;
                        }
                    });
                    </script>
                    """,
                    height=0,
                )

        st.markdown('<div style="height: 6px;"></div>', unsafe_allow_html=True)

        bar_input, bar_lang = st.columns([3.65, 1.35], vertical_alignment="bottom")
        with bar_input:
            with st.form("assistant_input_form", clear_on_submit=True, border=False):
                inp_c1, inp_c2 = st.columns([5.2, 0.95], vertical_alignment="center")
                with inp_c1:
                    typed_prompt = st.text_input(
                        "prompt",
                        placeholder=t["chat_placeholder"],
                        label_visibility="collapsed",
                        disabled=(remaining_turns == 0),
                    )
                with inp_c2:
                    submitted = st.form_submit_button(
                        "යවන්න" if lang_choice == "සිංහල" else "Send",
                        type="primary",
                        use_container_width=True,
                        disabled=(remaining_turns == 0),
                    )

        with bar_lang:
            reply_lang = st.pills(
                "පිළිතුර (Reply):" if lang_choice == "සිංහල" else "Reply in:",
                options=["සිංහල", "English", "Auto"],
                default="සිංහල" if lang_choice == "සිංහල" else "English",
                selection_mode="single",
                key="assistant_reply_lang",
            )
            if not reply_lang:
                reply_lang = "සිංහල" if lang_choice == "සිංහල" else "English"

        if remaining_turns == 0:
            st.warning(t["chat_quota_reached"].format(max=MAX_CHAT_TURNS))

        active_prompt = (typed_prompt.strip() if submitted and typed_prompt.strip() else None) or st.session_state.pending_prompt

        if active_prompt and remaining_turns > 0:
            st.session_state.pending_prompt = None
            with chat_box:
                with st.chat_message("user"):
                    st.markdown(active_prompt)
                with st.chat_message("assistant"):
                    with st.spinner("විශ්ලේෂණය කරමින්..." if lang_choice == "සිංහල" else "Analyzing shop data..."):
                        reply = ask_inventory_assistant(
                            api_key=api_key,
                            chat_history=st.session_state.chat_messages,
                            user_message=active_prompt,
                            rec_df=rec_df,
                            audit_report=audit_report,
                            forecast_days=forecast_days,
                            safety_stock_pct=safety_stock_pct,
                            has_stock=has_stock,
                            reply_language=reply_lang,
                        )
                    st.markdown(reply)

            st.session_state.chat_messages.append({"role": "user", "content": active_prompt})
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})
            st.session_state.chat_turns_used += 1
            st.rerun()