import html
import io
import math
import os
import re
from pathlib import Path
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.assistant import ask_inventory_assistant
from src.charts import build_budget_donut_chart, build_forecast_chart, build_stock_vs_demand_chart
from src.cleaner import clean_sales_data, load_sales_file
from src.exporters import (
    create_blank_template,
    format_whatsapp_po,
    prepare_export_df,
    render_export_popover,
    strip_leading_emoji,
)
from src.forecaster import forecast_all_products
from src.recommender import generate_recommendations
from src.ui_config import (
    APP_NAME,
    CUSTOM_CSS,
    ICON_ALERT,
    ICON_BOX,
    ICON_TREND_DOWN,
    ICON_WALLET,
    LOGO_SVG,
    MAX_CHAT_TURNS,
    TEXT,
)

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

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def _get_gemini_api_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return str(st.secrets["GEMINI_API_KEY"])
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "")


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
if "uploaded_files_store" not in st.session_state:
    st.session_state.uploaded_files_store = {}
if "seen_upload_sigs" not in st.session_state:
    st.session_state.seen_upload_sigs = set()
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0
if "use_demo_toggle" not in st.session_state:
    st.session_state.use_demo_toggle = demo_path.exists()
if st.session_state.pop("force_disable_demo", False):
    st.session_state.use_demo_toggle = False


def _remove_single_file(file_id: str):
    st.session_state.uploaded_files_store.pop(file_id, None)
    st.session_state.seen_upload_sigs.discard(file_id)
    st.session_state.pop(f"sel_file_{file_id}", None)
    st.session_state.uploader_key += 1
    st.session_state.chat_messages = []
    st.session_state.pending_prompt = None


def _reset_all_data():
    for fid in list(st.session_state.uploaded_files_store.keys()):
        st.session_state.pop(f"sel_file_{fid}", None)
    st.session_state.uploaded_files_store = {}
    st.session_state.seen_upload_sigs = set()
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
            uploaded_files = st.file_uploader(
                t["upload_label"],
                type=["xlsx", "xls", "csv"],
                accept_multiple_files=True,
                key=f"sales_uploader_{st.session_state.uploader_key}",
            )

            if st.session_state.uploaded_files_store:
                file_count = len(st.session_state.uploaded_files_store)
                sel_count = sum(
                    1
                    for fid, item in st.session_state.uploaded_files_store.items()
                    if st.session_state.get(f"sel_file_{fid}", item.get("selected", True))
                )
                hdr_txt = (
                    f"Uploaded files ({sel_count}/{file_count} selected)"
                    if lang_choice == "English"
                    else f"උඩුගත කළ files ({sel_count}/{file_count} තෝරා ඇත)"
                )
                st.caption(hdr_txt)

                for fid, f_info in list(st.session_state.uploaded_files_store.items()):
                    fc_chk, fc_name, fc_del = st.columns([0.55, 3.65, 0.85], vertical_alignment="center", gap="small")
                    with fc_chk:
                        is_selected = st.checkbox(
                            f"Select {f_info['name']}",
                            value=f_info.get("selected", True),
                            key=f"sel_file_{fid}",
                            label_visibility="collapsed",
                        )
                        st.session_state.uploaded_files_store[fid]["selected"] = is_selected
                    with fc_name:
                        safe_fname = html.escape(f_info["name"])
                        row_lbl = "rows" if lang_choice == "English" else "පේළි"
                        dim_style = "" if is_selected else ' style="opacity: 0.45;"'
                        st.markdown(
                            f'<div class="uploaded-file-item"{dim_style}>📄 {safe_fname}'
                            f'<div class="uploaded-file-meta">{f_info["rows"]:,} {row_lbl}</div></div>',
                            unsafe_allow_html=True,
                        )
                    with fc_del:
                        st.button(
                            "✕",
                            key=f"del_file_{fid}",
                            help=t["delete_file_help"],
                            use_container_width=True,
                            on_click=_remove_single_file,
                            args=(fid,),
                        )

                st.button(
                    t["clear_uploaded"],
                    use_container_width=True,
                    on_click=_reset_all_data,
                    key="popover_clear_btn",
                )

            st.download_button(
                label=t["download_template"],
                data=create_blank_template(),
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

if uploaded_files:
    added_any = False
    for uf in uploaded_files:
        fid = f"{uf.name}:{uf.size}"
        if fid not in st.session_state.seen_upload_sigs:
            try:
                new_df = load_cached_file(uf.getvalue(), uf.name)
                st.session_state.uploaded_files_store[fid] = {
                    "name": uf.name,
                    "rows": len(new_df),
                    "df": new_df,
                    "selected": True,
                }
                st.session_state.seen_upload_sigs.add(fid)
                added_any = True
            except Exception as e:
                st.error(f"{t['err_read']} ({uf.name}): {e}")
    if added_any:
        st.session_state.force_disable_demo = True
        st.session_state.chat_messages = []
        st.session_state.pending_prompt = None
        st.rerun()

selected_items = [
    item
    for item in st.session_state.uploaded_files_store.values()
    if item.get("selected", True)
]

raw_df = None
schema_mismatch = False
if use_demo and demo_path.exists():
    raw_df = load_cached_file(demo_path.read_bytes(), demo_path.name)
elif selected_items:
    if len(selected_items) == 1:
        raw_df = selected_items[0]["df"]
    else:
        col_sets = [
            {str(c).strip().lower() for c in item["df"].columns}
            for item in selected_items
        ]
        common_cols = set.intersection(*col_sets)
        if len(common_cols) < 3:
            schema_mismatch = True
        else:
            raw_df = pd.concat([item["df"] for item in selected_items], ignore_index=True)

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
    if raw_df is not None or st.session_state.uploaded_files_store:
        st.button(
            t["reset_data_btn"],
            use_container_width=True,
            on_click=_reset_all_data,
            key="nav_clear_data_btn",
        )

if schema_mismatch:
    file_names_str = ", ".join(f"`{item['name']}`" for item in selected_items)
    if lang_choice == "English":
        st.warning(
            f"**Column mismatch across selected files:** {file_names_str} have different column formats and cannot be combined into one analysis.\n\n"
            "• To analyze different datasets separately, open **Upload & Settings** and tick **only one file** at a time.\n"
            "• Multi-file selection is designed for combining files with matching columns (e.g., Jan + Feb POS exports from the same shop)."
        )
    else:
        st.warning(
            f"**තෝරාගත් files වල තීරු (Columns) නොගැලපේ:** {file_names_str} වල තීරු නම් එකිනෙකට වෙනස් නිසා ඒවා එකට එකතු කර විශ්ලේෂණය කළ නොහැක.\n\n"
            "• වෙනස් datasets බැලීමට **File Upload සහ සැකසුම්** විවෘත කර වරකට **එක් file එකක් පමණක්** tick (✓) කරන්න.\n"
            "• Files කිහිපයක් එකවර තේරීම සුදුසු වන්නේ එකම කඩේ සමාන තීරු සහිත මාසික files (උදා: ජනවාරි + පෙබරවාරි) එකතු කිරීමටයි."
        )
    st.stop()

if raw_df is None:
    if st.session_state.uploaded_files_store:
        msg = (
            "Tick at least one file inside 'Upload & Settings' to start analyzing."
            if lang_choice == "English"
            else "විශ්ලේෂණය ආරම්භ කිරීමට 'File Upload සහ සැකසුම්' තුළින් අවම වශයෙන් එක් file එකක්වත් තෝරන්න (✓)."
        )
        st.info(msg)
    else:
        st.info(t["no_data_info"])
    st.stop()

cols = list(raw_df.columns)
with col_map_placeholder:
    with st.expander(t["col_map_header"], expanded=bool(uploaded_files)):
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
                    po_clean = prepare_export_df(po_df, lang_choice, forecast_days)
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
                    render_export_popover(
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

            filt_df[action_col] = filt_df[action_col].apply(strip_leading_emoji)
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
                    format_whatsapp_po(po_df, lang_choice, forecast_days, supplier_name=selected_supplier),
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
                f'<div class="insp-action">{strip_leading_emoji(prod_row[action_col])}</div>'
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
        full_df[action_col] = full_df[action_col].apply(strip_leading_emoji)

        b_l, b_r = st.columns([4.2, 0.9], vertical_alignment="center")
        with b_l:
            st.markdown(f'<div class="pane-title">{t["breakdown_title"]}</div>', unsafe_allow_html=True)
        with b_r:
            bd_clean = prepare_export_df(full_df, lang_choice, forecast_days)
            bd_summary = (
                f"Generated: {today_str} &nbsp;|&nbsp; Products: {len(full_df)} &nbsp;|&nbsp; Est. Budget: LKR {total_order_budget:,.0f}"
                if lang_choice == "English"
                else f"දිනය: {today_str} &nbsp;|&nbsp; භාණ්ඩ: {len(full_df)} &nbsp;|&nbsp; ඇස්තමේන්තු වියදම: රු. {total_order_budget:,.0f}"
            )
            render_export_popover(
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
                render_export_popover(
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