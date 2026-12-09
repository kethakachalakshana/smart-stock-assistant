from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import re
import pandas as pd
from google import genai
from google.genai import types

# Cache only model names (never cache HTTP clients so sockets don't go stale across reruns)
_DISCOVERED_MODELS_CACHE: dict[str, list[str]] = {}
_WORKING_MODEL_CACHE: dict[str, str] = {}

_STOP_WORDS = {
    "the", "and", "for", "with", "this", "that", "from", "have", "what", "which",
    "how", "many", "much", "order", "stock", "price", "cost", "units", "items",
    "item", "product", "products", "supplier", "suppliers", "lkr", "need", "should",
    "monawada", "ganna", "ooni", "oni", "dan", "mage", "kade", "badu", "kiyanna",
}


def _run_with_timeout(fn, timeout_sec: float):
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(fn)
    try:
        return future.result(timeout=timeout_sec)
    except FuturesTimeoutError as exc:
        future.cancel()
        raise TimeoutError(f"AI request timed out after {timeout_sec}s") from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _extract_query_matched_products(rec_df: pd.DataFrame, user_message: str) -> pd.DataFrame:
    if rec_df.empty or not user_message:
        return rec_df.iloc[0:0]

    tokens = [
        tok for tok in re.findall(r"[a-zA-Z0-9\u0D80-\u0DFF]{3,}", user_message.lower())
        if tok not in _STOP_WORDS
    ]
    if not tokens:
        return rec_df.iloc[0:0]

    prod_lower = rec_df["product"].astype(str).str.lower()
    sup_lower = (
        rec_df["supplier"].astype(str).str.lower()
        if "supplier" in rec_df.columns
        else pd.Series("", index=rec_df.index)
    )

    mask = pd.Series(False, index=rec_df.index)
    for tok in tokens[:8]:
        mask |= prod_lower.str.contains(re.escape(tok), regex=True, na=False)
        mask |= sup_lower.str.contains(re.escape(tok), regex=True, na=False)

    return rec_df[mask].head(15)


def _build_compact_inventory_context(
    rec_df: pd.DataFrame,
    audit_report: dict,
    forecast_days: int,
    safety_stock_pct: int,
    has_stock: bool,
    user_message: str = "",
) -> str:
    total_items = len(rec_df)
    if total_items == 0:
        return "No inventory records available."

    matched_df = _extract_query_matched_products(rec_df, user_message)
    urgent_df = rec_df[rec_df["status_code"] == "URGENT_ORDER"].copy()
    over_df = rec_df[rec_df["status_code"] == "OVERSTOCK"].copy()
    other_df = rec_df[~rec_df["status_code"].isin(["URGENT_ORDER", "OVERSTOCK"])].head(25)

    compact_df = (
        pd.concat([matched_df, urgent_df, over_df, other_df], ignore_index=True)
        .drop_duplicates(subset=["product"])
        .head(50)
    )

    has_supplier = bool(audit_report.get("has_supplier_data", False)) and ("supplier" in rec_df.columns)
    has_unit_cost = "unit_cost" in rec_df.columns
    has_margin_diff = (
        has_unit_cost
        and ("unit_price" in rec_df.columns)
        and bool((rec_df["unit_price"] - rec_df["unit_cost"]).abs().gt(0.01).any())
    )
    perishable_count = int(rec_df["is_perishable"].sum()) if "is_perishable" in rec_df.columns else 0

    total_order_units = int(rec_df["order_qty"].sum())
    total_order_cost = float(rec_df["est_order_cost_lkr"].sum())
    urgent_total_cost = float(urgent_df["est_order_cost_lkr"].sum()) if not urgent_df.empty else 0.0
    urgent_total_units = int(urgent_df["order_qty"].sum()) if not urgent_df.empty else 0

    cost_col = "unit_cost" if has_unit_cost else "unit_price"
    overstock_value = (
        float((over_df["current_stock"] * over_df[cost_col]).sum())
        if (not over_df.empty and cost_col in over_df.columns)
        else 0.0
    )

    urgent_cum_map: dict[str, float] = {}
    if not urgent_df.empty:
        urgent_sorted = urgent_df.sort_values(
            ["days_of_stock_left", "est_order_cost_lkr"], ascending=[True, False]
        )
        running_sum = 0.0
        for _, ur in urgent_sorted.iterrows():
            running_sum += float(ur["est_order_cost_lkr"])
            urgent_cum_map[str(ur["product"])] = running_sum

    summary_lines = [
        f"Total products analyzed: {total_items}",
        f"Forecast horizon: {forecast_days} days | Safety stock buffer: {safety_stock_pct}%",
        f"Urgent reorder items: {len(urgent_df)} (Total Urgent Units: {urgent_total_units:,} | Exact Urgent Cost: LKR {urgent_total_cost:,.0f})",
        f"Overstocked items: {len(over_df)} (Exact Tied-up Capital: LKR {overstock_value:,.0f}) | Perishable-capped items: {perishable_count}",
        f"All-items recommended order units: {total_order_units:,} | Exact Total Budget: LKR {total_order_cost:,.0f}",
        f"Sales data date range: {audit_report.get('date_range_start')} to {audit_report.get('date_range_end')}",
    ]

    if has_margin_diff:
        summary_lines.append(
            "Pricing note: Wholesale UnitCost = Selling Price minus Profit Margin %; EstCost = OrderQty * UnitCost."
        )

    if has_supplier:
        ord_df = rec_df[rec_df["order_qty"] > 0]
        if not ord_df.empty:
            sup_grp = (
                ord_df.groupby("supplier", as_index=False)
                .agg(items=("product", "count"), units=("order_qty", "sum"), cost=("est_order_cost_lkr", "sum"))
                .sort_values("cost", ascending=False)
                .head(15)
            )
            sup_parts = [
                f"{r['supplier']} ({int(r['items'])} items, {int(r['units']):,} units, LKR {float(r['cost']):,.0f})"
                for _, r in sup_grp.iterrows()
            ]
            summary_lines.append("Exact Supplier Order Totals: " + "; ".join(sup_parts))

    summary_lines.append("")
    summary_lines.append("Key Product Breakdown:")

    for _, r in compact_df.iterrows():
        prod_name = str(r["product"])
        stk_str = str(int(r["current_stock"])) if has_stock else "N/A"
        cov_str = f"{r['days_of_stock_left']:.0f}d" if has_stock else "N/A"
        unit_cost = float(r.get("unit_cost", r.get("unit_price", 0.0)))
        unit_price = float(r.get("unit_price", unit_cost))

        parts = [f"- {prod_name}"]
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
        if prod_name in urgent_cum_map:
            parts.append(f"CumUrgentCost: {urgent_cum_map[prod_name]:,.0f}")
        parts.append(f"Cover: {cov_str}")

        eff_days = int(r.get("effective_horizon_days", forecast_days))
        if bool(r.get("is_perishable", False)) and eff_days < forecast_days:
            parts.append(f"PerishableCap: {eff_days}d")

        summary_lines.append(" | ".join(parts))

    if total_items > len(compact_df):
        summary_lines.append(
            f"... ({total_items - len(compact_df)} additional lower-priority items omitted; mention any specific product name to inspect it)"
        )

    return "\n".join(summary_lines)


def _create_client(api_key: str) -> genai.Client:
    try:
        if hasattr(types, "HttpRetryOptions"):
            opts = types.HttpOptions(
                timeout=20_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            )
        else:
            opts = types.HttpOptions(timeout=20_000)
        return genai.Client(api_key=api_key, http_options=opts)
    except Exception:
        return genai.Client(api_key=api_key)


def _discover_available_models(client: genai.Client, cache_key: str) -> list[str]:
    if cache_key in _DISCOVERED_MODELS_CACHE:
        return _DISCOVERED_MODELS_CACHE[cache_key]

    preferred = [
        "gemini-3.8-flash",
        "gemini-2.5-flash",
        "gemini-3.5-flash",
        "gemini-3-flash",
        "gemini-2.5-flash-lite",
    ]
    discovered: list[str] = []
    try:
        raw_models = _run_with_timeout(lambda: list(client.models.list()), timeout_sec=8.0)
        for m in raw_models:
            name = getattr(m, "name", "") or ""
            short_name = name.replace("models/", "").strip()
            lower_n = short_name.lower()
            if not short_name or "gemini" not in lower_n:
                continue
            if any(
                skip in lower_n
                for skip in (
                    "embedding", "imagen", "veo", "tts", "audio",
                    "robotics", "computer-use", "deep-research", "thinking",
                )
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

    stable_flash = sorted(
        [
            d for d in discovered
            if "flash" in d.lower()
            and "lite" not in d.lower()
            and not any(tag in d.lower() for tag in ("preview", "exp", "latest"))
            and d not in ordered
        ],
        reverse=True,
    )
    ordered.extend(stable_flash)

    other_flash = sorted(
        [d for d in discovered if "flash" in d.lower() and d not in ordered],
        reverse=True,
    )
    ordered.extend(other_flash)

    if not ordered:
        ordered = preferred[:3]

    final_list = ordered[:3]
    _DISCOVERED_MODELS_CACHE[cache_key] = final_list
    return final_list


def _format_friendly_error(err: Exception | None, reply_language: str) -> str:
    err_txt = str(err or "").lower()
    is_si = reply_language == "සිංහල"

    if isinstance(err, TimeoutError) or "timed out" in err_txt or "timeout" in err_txt:
        return (
            "AI සේවාවෙන් පිළිතුරු ලැබීමට ප්‍රමාද විය. කරුණාකර තත්පර 10කින් නැවත පණිවිඩය යවන්න."
            if is_si
            else "The AI service took too long to respond. Please wait a few seconds and try again."
        )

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
        "AI සහායක සමඟ සම්බන්ධ වීමේ තාවකාලික දෝෂයකි. කරුණාකර මොහොතකින් නැවත උත්සාහ කරන්න."
        if is_si
        else "Temporary connection issue with the AI assistant. Please try again in a moment."
    )


def _generate_with_safe_config(
    client: genai.Client,
    model_name: str,
    contents: list,
    system_instruction: str,
):
    base_kwargs = {
        "system_instruction": system_instruction,
        "temperature": 0.2,
        "max_output_tokens": 8192,
    }

    use_light_thinking = (
        hasattr(types, "ThinkingConfig")
        and "2.5-flash" in model_name.lower()
        and "lite" not in model_name.lower()
    )

    if use_light_thinking:
        try:
            kwargs_with_think = dict(base_kwargs)
            kwargs_with_think["thinking_config"] = types.ThinkingConfig(thinking_budget=256)
            return _run_with_timeout(
                lambda: client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(**kwargs_with_think),
                ),
                timeout_sec=22.0,
            )
        except Exception as e:
            if "thinking" not in str(e).lower():
                raise

    return _run_with_timeout(
        lambda: client.models.generate_content(
            model=model_name,
            contents=contents,
            config=types.GenerateContentConfig(**base_kwargs),
        ),
        timeout_sec=22.0,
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
    clean_key = (api_key or "").strip()
    if not clean_key:
        return (
            "GEMINI_API_KEY සකසා නොමැත. Streamlit Cloud Secrets හෝ .streamlit/secrets.toml වෙත API key එක එක් කරන්න."
            if reply_language == "සිංහල"
            else "GEMINI_API_KEY is not configured. Add it to Streamlit Secrets or .streamlit/secrets.toml."
        )

    inventory_context = _build_compact_inventory_context(
        rec_df,
        audit_report,
        forecast_days,
        safety_stock_pct,
        has_stock,
        user_message=user_message,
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
        "Rely on the pre-computed Exact Totals, Supplier Order Totals, and CumUrgentCost values whenever available so all arithmetic is 100% exact. "
        "Use UnitCost (wholesale cost) for purchase order budgets; mention SellPrice only if asked about retail price or margins. "
        "When PerishableCap is listed for an item, note that its order quantity is intentionally capped to avoid spoilage. "
        "When supplier names are available, group or filter purchase orders by supplier if requested. "
        "Do not invent products, suppliers, or prices. Keep answers practical, structured with bullet points, and clear. "
        f"{lang_instruction}\n\n"
        f"CURRENT SHOP INVENTORY DATA:\n{inventory_context}"
    )

    contents = []
    for msg in chat_history[-6:]:
        if msg.get("is_notice"):
            continue
        hist_role = "user" if msg.get("role") == "user" else "model"
        contents.append(types.Content(role=hist_role, parts=[types.Part.from_text(text=msg["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

    client = _create_client(clean_key)
    cache_key = clean_key[-8:]
    base_models = _discover_available_models(client, cache_key)

    models_to_try = list(base_models)
    cached_winner = _WORKING_MODEL_CACHE.get(cache_key)
    if cached_winner:
        models_to_try = [cached_winner] + [m for m in models_to_try if m != cached_winner]

    # Try at most 2 models per turn so UI stays responsive
    last_err = None
    for model_name in models_to_try[:2]:
        try:
            response = _generate_with_safe_config(
                client=client,
                model_name=model_name,
                contents=contents,
                system_instruction=system_instruction,
            )
            if response and response.text:
                _WORKING_MODEL_CACHE[cache_key] = model_name
                return response.text.strip()
        except Exception as e:
            last_err = e
            if _WORKING_MODEL_CACHE.get(cache_key) == model_name:
                _WORKING_MODEL_CACHE.pop(cache_key, None)
            continue

    return _format_friendly_error(last_err, reply_language)