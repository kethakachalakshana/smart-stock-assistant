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
    if total_items == 0:
        return "No inventory records available."

    urgent_df = rec_df[rec_df["status_code"] == "URGENT_ORDER"]
    over_df = rec_df[rec_df["status_code"] == "OVERSTOCK"]
    other_df = rec_df[~rec_df["status_code"].isin(["URGENT_ORDER", "OVERSTOCK"])].head(25)

    compact_df = (
        pd.concat([urgent_df, over_df, other_df], ignore_index=True)
        .drop_duplicates(subset=["product"])
        .head(45)
    )

    has_supplier = bool(audit_report.get("has_supplier_data", False)) and ("supplier" in rec_df.columns)
    has_unit_cost = "unit_cost" in rec_df.columns
    has_margin_diff = (
        has_unit_cost
        and ("unit_price" in rec_df.columns)
        and bool((rec_df["unit_price"] - rec_df["unit_cost"]).abs().gt(0.01).any())
    )
    perishable_count = int(rec_df["is_perishable"].sum()) if "is_perishable" in rec_df.columns else 0

    summary_lines = [
        f"Total products analyzed: {total_items}",
        f"Forecast horizon: {forecast_days} days | Safety stock buffer: {safety_stock_pct}%",
        f"Urgent reorder items: {len(urgent_df)} | Overstocked items: {len(over_df)} | Perishable-capped items: {perishable_count}",
        f"Total recommended order units: {int(rec_df['order_qty'].sum()):,}",
        f"Total estimated order budget (LKR, based on wholesale unit cost): {rec_df['est_order_cost_lkr'].sum():,.0f}",
        f"Sales data date range: {audit_report.get('date_range_start')} to {audit_report.get('date_range_end')}",
    ]

    if has_margin_diff:
        summary_lines.append(
            "Pricing note: Wholesale UnitCost is derived from Selling Price minus the shop's Profit Margin %; EstCostLKR = OrderQty * UnitCost."
        )

    if has_supplier:
        suppliers = sorted(rec_df["supplier"].dropna().astype(str).unique().tolist())
        summary_lines.append(f"Suppliers ({len(suppliers)}): {', '.join(suppliers[:20])}")

    summary_lines.append("")
    summary_lines.append("Key Product Breakdown:")

    for _, r in compact_df.iterrows():
        stk_str = str(int(r["current_stock"])) if has_stock else "N/A"
        cov_str = f"{r['days_of_stock_left']:.0f}d" if has_stock else "N/A"
        unit_cost = float(r.get("unit_cost", r.get("unit_price", 0.0)))
        unit_price = float(r.get("unit_price", unit_cost))

        parts = [f"- {r['product']}"]
        if has_supplier:
            parts.append(f"Supplier: {r.get('supplier', 'Unassigned')}")
        parts.append(f"Status: {r['status_code']}")
        parts.append(f"Stock: {stk_str}")
        parts.append(f"Demand({forecast_days}d): {int(r['predicted_sales'])}")
        parts.append(f"Order: {int(r['order_qty'])}")

        if has_margin_diff:
            parts.append(f"UnitCost: {unit_cost:,.0f} (SellPrice: {unit_price:,.0f})")
        else:
            parts.append(f"UnitCost: {unit_cost:,.0f}")

        parts.append(f"EstCost: {r['est_order_cost_lkr']:,.0f}")
        parts.append(f"Cover: {cov_str}")

        eff_days = int(r.get("effective_horizon_days", forecast_days))
        if bool(r.get("is_perishable", False)) and eff_days < forecast_days:
            parts.append(f"PerishableCap: {eff_days}d")

        summary_lines.append(" | ".join(parts))

    if total_items > len(compact_df):
        summary_lines.append(
            f"... ({total_items - len(compact_df)} additional lower-priority items omitted for brevity)"
        )

    return "\n".join(summary_lines)


def _discover_available_models(client: genai.Client) -> list[str]:
    preferred = [
        "gemini-3.8-flash",
        "gemini-3.5-flash",
        "gemini-3-flash",
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.5-pro",
    ]
    discovered: list[str] = []
    try:
        for m in client.models.list():
            name = getattr(m, "name", "") or ""
            short_name = name.replace("models/", "").strip()
            lower_n = short_name.lower()
            if not short_name or "gemini" not in lower_n:
                continue
            if any(
                skip in lower_n
                for skip in ("embedding", "imagen", "veo", "tts", "audio", "robotics", "computer-use", "deep-research")
            ):
                continue
            actions = (
                getattr(m, "supported_actions", None)
                or getattr(m, "supported_generation_methods", None)
                or []
            )
            if actions and "generateContent" not in actions:
                continue
            discovered.append(short_name)
    except Exception:
        pass

    ordered: list[str] = []
    for p in preferred:
        if p in discovered and p not in ordered:
            ordered.append(p)
    flash_models = sorted(
        [d for d in discovered if "flash" in d.lower() and d not in ordered],
        reverse=True,
    )
    ordered.extend(flash_models)
    for d in discovered:
        if d not in ordered:
            ordered.append(d)
    for p in preferred:
        if p not in ordered:
            ordered.append(p)
    return ordered[:6]


def _format_friendly_error(err: Exception | None, reply_language: str) -> str:
    err_txt = str(err or "").lower()
    is_si = reply_language == "සිංහල"

    if any(k in err_txt for k in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
        return (
            "AI සහායක දැනට කාර්යබහුලයි (Free tier සීමාවට ළඟා වී ඇත). කරුණාකර තත්පර 30–60කින් නැවත උත්සාහ කරන්න."
            if is_si
            else "The AI assistant is temporarily busy due to API rate limits. Please wait 30–60 seconds and try again."
        )

    if any(k in err_txt for k in ("401", "403", "api_key_invalid", "invalid api key", "permission_denied")):
        return (
            "GEMINI_API_KEY එක වලංගු නැත. Streamlit Secrets හෝ .streamlit/secrets.toml පරීක්ෂා කරන්න."
            if is_si
            else "The configured GEMINI_API_KEY is invalid or lacks permission. Please check your Streamlit Secrets."
        )

    return (
        f"AI සහායක සම්බන්ධ වීමේ දෝෂයකි: {err}"
        if is_si
        else f"Assistant connection error: {err}"
    )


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
            "Keep product names, supplier names, and LKR numbers accurate."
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
        "Base all numbers, stock levels, order quantities, suppliers, and LKR budgets strictly on the provided shop data. "
        "Use UnitCost (wholesale cost) for purchase order budgets; mention SellPrice only if asked about retail price or margins. "
        "When PerishableCap is listed for an item, note that its order quantity is intentionally capped to avoid spoilage. "
        "When supplier names are available, group or filter purchase orders by supplier if requested. "
        "Do not invent products, suppliers, or prices. Keep answers practical, structured with bullet points, and concise (200 to 320 words). "
        f"{lang_instruction}\n\n"
        f"CURRENT SHOP INVENTORY DATA:\n{inventory_context}"
    )

    contents = []
    for msg in chat_history[-6:]:
        hist_role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=hist_role, parts=[types.Part.from_text(text=msg["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

    client = genai.Client(api_key=api_key.strip())
    models_to_try = _discover_available_models(client)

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

    return _format_friendly_error(last_err, reply_language)