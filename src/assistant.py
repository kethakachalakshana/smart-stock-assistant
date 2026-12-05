import re
import time
import pandas as pd
from google import genai
from google.genai import types

FALLBACK_MODELS = [
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]


def _clean_repetition(text: str) -> str:
    """Remove accidental consecutive duplicate lines or repeated phrases."""
    if not text:
        return ""
    lines = text.splitlines()
    cleaned_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and cleaned_lines and stripped == cleaned_lines[-1].strip():
            continue
        cleaned_lines.append(line)
    result = "\n".join(cleaned_lines)
    result = re.sub(r"(.{20,}?)\1{2,}", r"\1", result)
    return result.strip()


def _build_inventory_context(
    rec_df: pd.DataFrame,
    audit_report: dict,
    forecast_days: int,
    safety_stock_pct: int,
    has_stock: bool,
) -> str:
    total_units = int(rec_df["order_qty"].sum())
    total_budget = float(rec_df["est_order_cost_lkr"].sum())
    urgent_df = rec_df[rec_df["status_code"] == "URGENT_ORDER"]
    over_df = rec_df[rec_df["status_code"] == "OVERSTOCK"]

    lines = [
        f"Forecast Horizon: Next {forecast_days} days | Safety Stock Buffer: {safety_stock_pct}%",
        f"Sales Data Range: {audit_report.get('date_range_start')} to {audit_report.get('date_range_end')}",
        f"Products Analyzed: {len(rec_df)} | Urgent Items: {len(urgent_df)} | Overstocked Items: {len(over_df)}",
        f"Total Recommended Order Units: {total_units:,} | Estimated Total Budget: LKR {total_budget:,.0f}",
        "",
        "PRODUCT INVENTORY & FORECAST TABLE:",
    ]

    for _, row in rec_df.head(35).iterrows():
        stock_txt = f"Stock={int(row['current_stock'])}" if has_stock else "Stock=N/A"
        cover_txt = f"Cover={row['days_of_stock_left']:.0f}d" if has_stock else ""
        price_txt = f"UnitPrice=LKR {row['unit_price']:,.0f}" if row["unit_price"] > 0 else "UnitPrice=N/A"
        cost_txt = f"OrderCost=LKR {row['est_order_cost_lkr']:,.0f}" if row["est_order_cost_lkr"] > 0 else ""
        lines.append(
            f"- {row['product']} | Status={row['status_code']} | {stock_txt} | "
            f"{forecast_days}d_Demand={int(row['predicted_sales'])} | OrderQty={int(row['order_qty'])} | "
            f"{cover_txt} | {price_txt} | {cost_txt} | Trend={row['trend_change_pct']:+.1f}%"
        )

    return "\n".join(lines)


def ask_inventory_assistant(
    api_key: str,
    chat_history: list[dict],
    user_message: str,
    rec_df: pd.DataFrame,
    audit_report: dict,
    forecast_days: int = 30,
    safety_stock_pct: int = 15,
    has_stock: bool = True,
    reply_language: str = "සිංහල",
) -> str:
    if not api_key or not api_key.strip():
        return (
            "API Key එක සොයාගත නොහැක. කරුණාකර `.streamlit/secrets.toml` හෝ Streamlit Cloud Secrets වෙත "
            "`GEMINI_API_KEY` ඇතුළත් කරන්න."
        )

    inventory_context = _build_inventory_context(
        rec_df, audit_report, forecast_days, safety_stock_pct, has_stock
    )

    if "Sinhala" in reply_language or "සිංහල" in reply_language:
        lang_instruction = (
            "ALWAYS reply in clear, natural Sri Lankan Sinhala Unicode script (සිංහල අකුරෙන්), "
            "even if the user writes in Singlish or English. Keep product names and LKR currency values readable."
        )
    elif "English" in reply_language:
        lang_instruction = (
            "ALWAYS reply in clear, concise, professional business English, "
            "even if the user writes in Sinhala or Singlish."
        )
    else:
        lang_instruction = (
            "Detect the language/script of the user's latest message and reply in the EXACT SAME style: "
            "Sinhala script for Sinhala, clean Sri Lankan Singlish for Singlish, or English for English."
        )

    system_instruction = f"""You are ShelfLedger AI, a practical, trustworthy retail inventory advisor for Sri Lankan shop owners.

LANGUAGE RULE (CRITICAL):
- {lang_instruction}

ACCURACY & HONESTY RULE:
- Rely ONLY on the live shop inventory & forecast data below.
- Notice what columns exist: you have UnitPrice (selling/unit price), Stock, Forecasted Demand, OrderQty, and OrderCost. If cost-of-goods/profit margin is NOT in the dataset, honestly mention that profit margin isn't recorded, and instead highlight the highest-revenue / fastest-moving items based on projected demand and unit price!
- Never repeat sentences or loop text. Keep answers well-structured with bullet points and LKR figures formatted with commas.
- Provide a thorough, practical, and well-structured explanation (around 350 to 450 words) with clear headings or numbered steps so the shop owner gets actionable business advice.
    - Include concrete numbers from the data (for example, calculate total tied-up stock value = current_stock * unit_price, suggest exact bundle prices or discount percentages, and explain why each step works).
    - Always finish every sentence completely and use pure, natural script for the chosen language (never mix random foreign characters like Chinese/Japanese into Sinhala or English replies).

LIVE SHOP DATA:
{inventory_context}
"""

    contents = []
    for msg in chat_history[-6:]:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
        )
    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=user_message)])
    )

    client = genai.Client(api_key=api_key.strip())
    last_error = ""

    for model_name in FALLBACK_MODELS:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0.45,
                        max_output_tokens=3500,
                    ),
                )
                reply_text = _clean_repetition(response.text or "")
                if reply_text:
                    return reply_text
            except Exception as exc:
                last_error = str(exc)
                err_lower = last_error.lower()
                if ("ssl" in err_lower or "eof" in err_lower or "connection" in err_lower or "timeout" in err_lower) and attempt == 0:
                    time.sleep(1.2)
                    continue
                break

    return f"සම්බන්ධතා දෝෂයක් ඇතිවිය (කරුණාකර නැවත උත්සාහ කරන්න): {last_error}"