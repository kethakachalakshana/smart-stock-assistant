import pandas as pd
from google import genai
from google.genai import types


def _build_compact_inventory_context(
    rec_df: pd.DataFrame,
    audit_report: dict,
    forecast_days: int,
    safety_stock_pct: int,
    has_stock: bool,
) -> str:
    total_items = len(rec_df)
    urgent_df = rec_df[rec_df["status_code"] == "URGENT_ORDER"]
    over_df = rec_df[rec_df["status_code"] == "OVERSTOCK"]
    other_df = rec_df[~rec_df["status_code"].isin(["URGENT_ORDER", "OVERSTOCK"])].head(25)

    # Cap total rows sent to LLM so large catalogs never exceed token limits
    compact_df = pd.concat([urgent_df, over_df, other_df], ignore_index=True).drop_duplicates(subset=["product"]).head(45)

    summary_lines = [
        f"Total products analyzed: {total_items}",
        f"Forecast horizon: {forecast_days} days | Safety stock buffer: {safety_stock_pct}%",
        f"Urgent reorder items: {len(urgent_df)} | Overstocked items: {len(over_df)}",
        f"Total recommended order units: {int(rec_df['order_qty'].sum()):,}",
        f"Total estimated order budget (LKR): {rec_df['est_order_cost_lkr'].sum():,.0f}",
        f"Sales data date range: {audit_report.get('date_range_start')} to {audit_report.get('date_range_end')}",
        "",
        "Key Product Breakdown (Product | Status | Stock | ForecastDemand | OrderQty | UnitPriceLKR | EstCostLKR | CoverDays):",
    ]

    for _, r in compact_df.iterrows():
        stk_str = str(int(r["current_stock"])) if has_stock else "N/A"
        cov_str = f"{r['days_of_stock_left']:.0f}d" if has_stock else "N/A"
        summary_lines.append(
            f"- {r['product']} | {r['status_code']} | Stock: {stk_str} | "
            f"Demand: {int(r['predicted_sales'])} | Order: {int(r['order_qty'])} | "
            f"Price: {r['unit_price']:,.0f} | Cost: {r['est_order_cost_lkr']:,.0f} | Cover: {cov_str}"
        )

    if total_items > len(compact_df):
        summary_lines.append(f"... ({total_items - len(compact_df)} additional lower-priority items omitted for brevity)")

    return "\n".join(summary_lines)


def ask_inventory_assistant(
    api_key: str,
    chat_history: list[dict],
    user_message: str,
    rec_df: pd.DataFrame,
    audit_report: dict,
    forecast_days: int = 30,
    safety_stock_pct: int = 15,
    has_stock: bool = True,
    reply_language: str = "English",
) -> str:
    if not api_key or not api_key.strip():
        return (
            "GEMINI_API_KEY සකසා නොමැත. Streamlit Cloud Secrets හෝ .streamlit/secrets.toml වෙත API key එක එක් කරන්න."
            if reply_language == "සිංහල"
            else "GEMINI_API_KEY is not configured. Add it to Streamlit Secrets or .streamlit/secrets.toml."
        )

    inventory_context = _build_compact_inventory_context(
        rec_df, audit_report, forecast_days, safety_stock_pct, has_stock
    )

    if reply_language == "සිංහල":
        lang_instruction = (
            "Respond strictly in clear, natural Sri Lankan Sinhala (සිංහල Unicode). "
            "Keep product names and LKR numbers accurate."
        )
    elif reply_language == "English":
        lang_instruction = "Respond strictly in clear, professional English."
    else:
        lang_instruction = (
            "Match the language of the user's message (Sinhala Unicode if written in Sinhala, "
            "Singlish/English if written in Singlish or English)."
        )

    system_instruction = (
        "You are StockPulse AI, an inventory and purchasing advisor for a Sri Lankan retail shop. "
        "Base all numbers, stock levels, order quantities, and LKR budgets strictly on the provided shop data. "
        "Do not invent products or prices. Keep answers practical, structured with bullet points, and concise (200 to 320 words). "
        f"{lang_instruction}\n\n"
        f"CURRENT SHOP INVENTORY DATA:\n{inventory_context}"
    )

    contents = []
    for msg in chat_history[-6:]:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

    client = genai.Client(api_key=api_key.strip())
    models_to_try = ["gemini-2.5-flash", "gemini-2.0-flash"]

    last_err = None
    for model_name in models_to_try:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.3,
                    max_output_tokens=8192,
                ),
            )
            if response and response.text:
                return response.text.strip()
        except Exception as e:
            last_err = e
            continue

    return (
        f"AI සහායක සම්බන්ධ වීමේ දෝෂයකි: {last_err}"
        if reply_language == "සිංහල"
        else f"Assistant connection error: {last_err}"
    )