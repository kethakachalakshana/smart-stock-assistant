import html
import io
import re
import pandas as pd
import streamlit as st

from src.ui_config import APP_NAME


def strip_leading_emoji(text: str) -> str:
    return re.sub(r"^[\U0001F300-\U0001FAFF\u2600-\u27BF]+\s*", "", str(text)).strip()


def prepare_export_df(df: pd.DataFrame, lang: str, forecast_days: int) -> pd.DataFrame:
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
        export_df[action_col] = export_df[action_col].apply(strip_leading_emoji)
    return export_df.rename(columns={k: v for k, v in rename_map.items() if k in export_df.columns})


def df_to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Sheet1") -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
        ws = writer.sheets[sheet_name]
        for col_cells in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col_cells)
            ws.column_dimensions[col_cells[0].column_letter].width = min(max(max_len + 4, 12), 48)
    return buffer.getvalue()


def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


@st.cache_data(show_spinner=False)
def render_table_pdf_bytes(df: pd.DataFrame, title: str, summary_txt: str) -> bytes | None:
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


def render_export_popover(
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
        pdf_bytes = render_table_pdf_bytes(export_df, pdf_title, pdf_summary)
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
            data=df_to_excel_bytes(export_df, sheet_name=sheet_name),
            file_name=f"{file_prefix}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key=f"{key_prefix}_xlsx",
        )
        st.download_button(
            label="CSV (.csv)",
            data=df_to_csv_bytes(export_df),
            file_name=f"{file_prefix}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"{key_prefix}_csv",
        )


def create_blank_template() -> bytes:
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
    return df_to_excel_bytes(sample, sheet_name="Sales_Template")


def format_whatsapp_po(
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