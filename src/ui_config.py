APP_NAME = "StockPulse"
MAX_CHAT_TURNS = 15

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

CUSTOM_CSS = """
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

/* Lock Upload & Settings popover width so warning captions wrap cleanly without stretching */
div[data-baseweb="popover"]:has([data-testid="stPopoverBody"]),
div[data-baseweb="popover"]:has([data-testid="stPopoverBody"]) > div,
[data-testid="stPopoverBody"] {
    width: 340px !important;
    min-width: 340px !important;
    max-width: 340px !important;
    box-sizing: border-box !important;
}
[data-testid="stPopoverBody"] [data-testid="stVerticalBlock"],
[data-testid="stPopoverBody"] [data-testid="stElementContainer"],
[data-testid="stPopoverBody"] [data-testid="stMarkdownContainer"],
[data-testid="stPopoverBody"] [data-testid="stCaptionContainer"],
[data-testid="stPopoverBody"] [data-testid="stFileUploader"] {
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
}
[data-testid="stPopoverBody"] [data-testid="stCaptionContainer"] p {
    white-space: normal !important;
    word-break: break-word !important;
    line-height: 1.4 !important;
}
@media (max-width: 420px) {
    div[data-baseweb="popover"]:has([data-testid="stPopoverBody"]),
    div[data-baseweb="popover"]:has([data-testid="stPopoverBody"]) > div,
    [data-testid="stPopoverBody"] {
        width: 92vw !important;
        min-width: 92vw !important;
        max-width: 92vw !important;
    }
}

.uploaded-file-item {
    background: rgba(15, 23, 42, 0.9);
    border: 1px solid rgba(55, 65, 81, 0.85);
    border-radius: 8px;
    padding: 0.38rem 0.6rem;
    font-size: 0.78rem;
    color: #E5E7EB;
    line-height: 1.3;
    word-break: break-word;
}
.uploaded-file-meta {
    font-size: 0.69rem;
    color: #34D399;
    font-weight: 600;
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
"""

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
        "upload_label": "Upload sales files (.xlsx, .csv)",
        "uploaded_files_hdr": "Uploaded files ({n})",
        "delete_file_help": "Delete this file",
        "clear_uploaded": "Delete all uploaded files",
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
        "no_data_info": "Click 'Upload & Settings' in the top right to upload sales files or enable the sample dataset.",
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
        "upload_label": "විකුණුම් files දාන්න (.xlsx, .csv)",
        "uploaded_files_hdr": "උඩුගත කළ files ({n})",
        "delete_file_help": "මෙම file එක ඉවත් කරන්න",
        "clear_uploaded": "සියලුම files මකන්න",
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
        "no_data_info": "ආරම්භ කිරීමට දකුණු පැත්තේ උඩ 'File Upload සහ සැකසුම්' click කර files දාන්න.",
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