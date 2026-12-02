import re
import pandas as pd
from google import genai
from google.genai import types

# Full Flash models first for clean Sinhala/Singlish, lite models as fallback
FALLBACK_MODELS = [
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
]


def _clean_repetition(text: str) -> str:
    """Safety net: collapse accidental word repetition loops."""
    return re.sub(r"\b(\w+)(\s+\1){3,}\b", r"\1", text, flags=re.IGNORECASE)


def _build_shop_context(
    rec_df: pd.DataFrame,
    audit_report: dict,
    forecast_days: int,
    safety_stock_pct: int,
    has_stock: bool,
) -> str:
    """Convert the current shop forecast & inventory state into a compact context for Gemini."""
    urgent_count = int((rec_df["status_code"] == "URGENT_ORDER").sum())
    overstock_count = int((rec_df["status_code"] == "OVERSTOCK").sum())
    total_order_units = int(rec_df["order_qty"].sum())
    total_budget = float(rec_df["est_order_cost_lkr"].sum())

    lines = [
        "=== CURRENT SHOP INVENTORY & FORECAST SUMMARY ===",
        f"Data Date Range: {audit_report.get('date_range_start')} to {audit_report.get('date_range_end')}",
        f"Products Analyzed: {len(rec_df)} (out of {audit_report.get('total_unique_products', len(rec_df))})",
        f"Forecast Horizon: Next {forecast_days} days | Safety Stock Buffer: {safety_stock_pct}%",
        f"Has Current Stock Data: {'Yes' if has_stock else 'No (Forecast Only)'}",
        f"Urgent Reorders (<10 days cover): {urgent_count if has_stock else 'N/A'}",
        f"Overstocked Items: {overstock_count if has_stock else 'N/A'}",
        f"Total Recommended Order Units: {total_order_units:,}",
        f"Estimated Total Order Budget: LKR {total_budget:,.0f}" if total_budget > 0 else "Estimated Total Order Budget: Unit prices not provided",
        "",
        "=== PRODUCT-BY-PRODUCT BREAKDOWN ===",
    ]

    for _, row in rec_df.head(50).iterrows():
        stk = int(row["current_stock"]) if (has_stock and pd.notna(row["current_stock"])) else "N/A"
        cov = f"{row['days_of_stock_left']:.1f}d" if (has_stock and pd.notna(row.get("days_of_stock_left"))) else "N/A"
        price = f"LKR {row['unit_price']:,.0f}" if row.get("unit_price", 0) > 0 else "N/A"
        cost = f"LKR {row['est_order_cost_lkr']:,.0f}" if row.get("est_order_cost_lkr", 0) > 0 else "N/A"
        trend = f"{row.get('trend_change_pct', 0):+.1f}%"

        lines.append(
            f"- {row['product']} | Status: {row['status_code']} | On Hand: {stk} | "
            f"{forecast_days}d Demand: {int(row['predicted_sales'])} | Order Qty: {int(row['order_qty'])} | "
            f"Cover: {cov} | Unit Price: {price} | Est. Order Cost: {cost} | Trend: {trend} | Note: {row['reason_en']}"
        )

    return "\n".join(lines)


def ask_inventory_assistant(
    api_key: str,
    chat_history: list[dict],
    user_message: str,
    rec_df: pd.DataFrame,
    audit_report: dict,
    forecast_days: int,
    safety_stock_pct: int,
    has_stock: bool,
) -> str:
    """Send the user's question along with live shop data to Gemini with automatic model fallback."""
    if not api_key or not api_key.strip():
        return "API Key එක සොයාගත නොහැක. `.streamlit/secrets.toml` හෝ Streamlit Cloud Secrets වල `GEMINI_API_KEY` ඇතුළත් කරන්න."

    shop_context = _build_shop_context(
        rec_df=rec_df,
        audit_report=audit_report,
        forecast_days=forecast_days,
        safety_stock_pct=safety_stock_pct,
        has_stock=has_stock,
    )

    system_instruction = f"""You are ShelfLedger Assistant, a practical, sharp retail inventory & business advisor for a Sri Lankan shop owner.

LANGUAGE RULES (CRITICAL):
- You must fluently understand Sinhala (සිංහල), Singlish (Sinhala written in English letters, e.g., "mata kiyanna urgent monawada"), and English.
- Always match the user's exact script without mixing scripts:
  * If the user writes in Sinhala Unicode script -> reply completely in natural, clear Sinhala script.
  * If the user writes in Singlish (English letters) -> reply completely in clear, friendly Singlish using ONLY English letters (do NOT mix Sinhala Unicode characters into a Singlish reply).
  * If the user writes in English -> reply completely in clear, concise English.
- If the user asks for a WhatsApp message to a supplier, write it ready to copy-paste cleanly.

DATA ACCURACY RULES:
- Base EVERY number, product name, stock level, order quantity, and LKR cost strictly on the live shop data below.
- Never invent products, prices, or sales figures that are not in the data.
- If the user asks about a budget limit (e.g., "500,000 LKR"), prioritize URGENT_ORDER items first, calculate exact quantities/costs that fit their budget, and explain clearly.
- Keep answers direct, actionable, and easy to scan using bullet points and bold numbers.

{shop_context}
"""

    client = genai.Client(api_key=api_key.strip())

    contents = []
    for msg in chat_history[-8:]:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
        )
    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=user_message)])
    )

    errors = []
    for model_name in FALLBACK_MODELS:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.5,
                    max_output_tokens=4096,
                ),
            )
            if response.text:
                return _clean_repetition(response.text)
        except Exception as e:
            err = str(e)
            errors.append(f"{model_name}: {err[:140]}")
            if "API_KEY_INVALID" in err or "401" in err or "403" in err:
                return "Gemini API Key එක වැරදියි හෝ අවලංගුයි. කරුණාකර ඔබේ `GEMINI_API_KEY` එක පරීක්ෂා කරන්න."
            if "429" in err or "RESOURCE_EXHAUSTED" in err or "404" in err or "NOT_FOUND" in err:
                continue
            return f"සම්බන්ධතා දෝෂයක් ඇතිවිය: {err}"

    joined_errors = "\n".join(errors)
    return (
        "දැනට Gemini Free Tier සීමාව ඉක්මවා ඇත (හෝ model සම්බන්ධතා දෝෂයක් ඇත).\n\n"
        f"**තාක්ෂණික විස්තරය:**\n```text\n{joined_errors}\n```"
    )