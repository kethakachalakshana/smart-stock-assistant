from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import hashlib
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
import pandas as pd
from google import genai
from google.genai import types

# Caches for discovered models, last working model, permanent 404s, temporary rate-limit cooldowns, and fast repeat replies
_DISCOVERED_MODELS_CACHE: dict[str, list[str]] = {}
_WORKING_MODEL_CACHE: dict[str, str] = {}
_DEAD_MODELS: set[str] = set()
_MODEL_COOLDOWN_UNTIL: dict[str, float] = {}
_NO_THINKING_CONFIG_MODELS: set[str] = set()
_RESPONSE_CACHE: dict[str, str] = {}
_MAX_CACHE_ENTRIES = 120

_STOP_WORDS = {
    "the", "and", "for", "with", "this", "that", "from", "have", "what", "which",
    "how", "many", "much", "order", "stock", "price", "cost", "units", "items",
    "item", "product", "products", "supplier", "suppliers", "lkr", "need", "should",
    "monawada", "ganna", "ooni", "oni", "dan", "mage", "kade", "badu", "kiyanna",
}


def _get_optional_secret(secret_name: str) -> str:
    try:
        import streamlit as st
        if secret_name in st.secrets:
            return str(st.secrets[secret_name]).strip()
    except Exception:
        pass
    return os.getenv(secret_name, "").strip()


def _parse_api_keys(api_key: str) -> list[str]:
    raw_keys = [k.strip() for k in re.split(r"[\s,;]+", api_key or "") if k.strip()]
    extra = _get_optional_secret("GEMINI_API_KEYS")
    if extra:
        for k in re.split(r"[\s,;]+", extra):
            k = k.strip()
            if k and k not in raw_keys:
                raw_keys.append(k)
    return raw_keys


def _run_with_timeout(fn, timeout_sec: float):
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(fn)
    try:
        return future.result(timeout=timeout_sec)
    except FuturesTimeoutError as exc:
        future.cancel()
        raise TimeoutError(f"Timed out after {int(timeout_sec)}s") from exc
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


def _discover_available_models(client: genai.Client, cache_key: str) -> list[str]:
    if cache_key in _DISCOVERED_MODELS_CACHE:
        cached = [m for m in _DISCOVERED_MODELS_CACHE[cache_key] if m not in _DEAD_MODELS]
        if cached:
            return cached

    preferred = [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-flash-latest",
    ]
    skip_keywords = (
        "embedding", "imagen", "image", "veo", "tts", "audio", "live",
        "robotics", "computer-use", "deep-research", "thinking", "aqa", "gemma",
        "1.5-", "1.0-", "pro", "001", "tuning",
    )

    discovered: list[str] = []
    try:
        raw_models = _run_with_timeout(lambda: list(client.models.list()), timeout_sec=8.0)
        for m in raw_models:
            name = getattr(m, "name", "") or ""
            short_name = name.replace("models/", "").strip()
            lower_n = short_name.lower()
            if not short_name or "gemini" not in lower_n or "flash" not in lower_n:
                continue
            if any(skip in lower_n for skip in skip_keywords):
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
        if p in discovered and p not in ordered and p not in _DEAD_MODELS:
            ordered.append(p)

    stable_flash = sorted(
        [
            d for d in discovered
            if "lite" not in d.lower()
            and not any(tag in d.lower() for tag in ("preview", "exp"))
            and d not in ordered
            and d not in _DEAD_MODELS
        ],
        reverse=True,
    )
    ordered.extend(stable_flash)

    other_flash = sorted(
        [d for d in discovered if d not in ordered and d not in _DEAD_MODELS],
        reverse=True,
    )
    ordered.extend(other_flash)

    if ordered:
        final_list = ordered[:6]
        _DISCOVERED_MODELS_CACHE[cache_key] = final_list
        return final_list

    return [p for p in preferred if p not in _DEAD_MODELS]


def _is_transient_error(err: Exception | None) -> bool:
    if isinstance(err, TimeoutError):
        return True
    txt = str(err or "").lower()
    return any(
        k in txt
        for k in (
            "429", "500", "502", "503", "504",
            "resource_exhausted", "overloaded", "unavailable",
            "quota", "rate limit", "too many requests", "timeout", "timed out",
        )
    )


def _is_dead_model_error(err: Exception | None) -> bool:
    txt = str(err or "").lower()
    return any(k in txt for k in ("404", "not_found", "not found", "no longer available", "deprecated", "unsupported model"))


def _is_bad_key_error(err: Exception | None) -> bool:
    txt = str(err or "").lower()
    return any(k in txt for k in ("401", "403", "api_key_invalid", "invalid api key", "permission_denied"))


def _build_gen_config(system_instruction: str, model_name: str, use_thinking_cap: bool = True):
    kwargs = {
        "system_instruction": system_instruction,
        "temperature": 0.2,
        "max_output_tokens": 4096,
    }
    # Prevent gemini-2.5-flash from spending 20+ seconds in deep thinking and hitting timeout
    if (
        use_thinking_cap
        and "2.5" in model_name
        and "lite" not in model_name.lower()
        and model_name not in _NO_THINKING_CONFIG_MODELS
        and hasattr(types, "ThinkingConfig")
    ):
        kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=512)
    return types.GenerateContentConfig(**kwargs)


def _extract_response_text(response) -> str:
    if response is None:
        return ""
    try:
        if response.text:
            return response.text.strip()
    except Exception:
        pass
    try:
        candidates = getattr(response, "candidates", None) or []
        for cand in candidates:
            content = getattr(cand, "content", None)
            parts = getattr(content, "parts", None) or []
            texts = [getattr(p, "text", "") for p in parts if getattr(p, "text", "")]
            if texts:
                return "\n".join(texts).strip()
    except Exception:
        pass
    return ""


def _call_groq_backup(
    system_instruction: str,
    chat_history: list[dict],
    user_message: str,
) -> str | None:
    groq_key = _get_optional_secret("GROQ_API_KEY")
    if not groq_key:
        return None

    messages = [{"role": "system", "content": system_instruction}]
    for msg in chat_history[-4:]:
        content = str(msg.get("content", "")).strip()
        if not content or msg.get("is_notice") or "කාර්යබහුලයි" in content or "temporarily busy" in content.lower():
            continue
        role = "user" if msg.get("role") == "user" else "assistant"
        messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_message})

    for model_name in ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
        payload = json.dumps({
            "model": model_name,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 2048,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {groq_key}",
                "Content-Type": "application/json",
                "User-Agent": "StockPulse/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=18) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                choices = data.get("choices") or []
                if choices:
                    txt = str(choices[0].get("message", {}).get("content", "")).strip()
                    if txt:
                        return txt
        except Exception:
            continue
    return None


def _parse_budget_lkr(text: str) -> float | None:
    low = text.lower()
    m_lak = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakhs?|laks?|lac|ලක්ෂ)", low)
    if m_lak:
        return float(m_lak.group(1)) * 100_000.0
    m_si_lak = re.search(r"ලක්ෂ\s*(\d+(?:\.\d+)?)", low)
    if m_si_lak:
        return float(m_si_lak.group(1)) * 100_000.0
    m_k = re.search(r"(\d+(?:\.\d+)?)\s*k\b", low)
    if m_k:
        return float(m_k.group(1)) * 1_000.0
    nums = re.findall(r"\d[\d,]{2,}", low)
    for n in nums:
        val = float(n.replace(",", ""))
        if val >= 1000:
            return val
    return None


def _build_local_data_fallback(
    rec_df: pd.DataFrame,
    audit_report: dict,
    user_message: str,
    forecast_days: int,
    has_stock: bool,
    reply_language: str,
) -> str:
    """Zero-error deterministic fallback using exact rec_df numbers when all cloud AI APIs are busy."""
    msg_low = (user_message or "").lower()
    has_si_chars = bool(re.search(r"[\u0D80-\u0DFF]", user_message or ""))
    is_si = (reply_language == "සිංහල") or (reply_language == "Auto" and has_si_chars)

    if rec_df.empty:
        return (
            "දැනට විශ්ලේෂණය කිරීමට තොග දත්ත නොමැත."
            if is_si
            else "No inventory data is currently loaded to analyze."
        )

    urgent_df = rec_df[rec_df["status_code"] == "URGENT_ORDER"].copy()
    if not urgent_df.empty and "days_of_stock_left" in urgent_df.columns:
        urgent_df = urgent_df.sort_values(["days_of_stock_left", "est_order_cost_lkr"], ascending=[True, False])
    order_df = rec_df[rec_df["order_qty"] > 0].copy()
    if not order_df.empty and "days_of_stock_left" in order_df.columns:
        order_df = order_df.sort_values(["days_of_stock_left", "est_order_cost_lkr"], ascending=[True, False])
    over_df = rec_df[rec_df["status_code"] == "OVERSTOCK"].copy()
    cost_col = "unit_cost" if "unit_cost" in rec_df.columns else "unit_price"

    footer = (
        "\n\n*(සටහන: AI cloud සේවාව මොහොතකට කාර්යබහුල නිසා ඔබේ සැබෑ දත්ත වලින් සෘජුවම ගණනය කර ලබා දුන් නිවැරදි සාරාංශයකි.)*"
        if is_si
        else "\n\n*(Note: Generated directly from your exact inventory calculations while cloud AI is momentarily busy.)*"
    )

    # 1. WhatsApp PO request
    if any(k in msg_low for k in ("whatsapp", "supplier", "message", "po", "සැපයුම්කරු", "ඇණවුමක්")):
        target_df = urgent_df if not urgent_df.empty else order_df.head(15)
        if target_df.empty:
            return (
                "දැනට සැපයුම්කරුවන්ට ඇණවුම් කිරීමට අවශ්‍ය හදිසි භාණ්ඩ නොමැත."
                if is_si
                else "No urgent items currently require ordering from suppliers."
            ) + footer
        lines = [
            f"*භාණ්ඩ ඇණවුම — දින {forecast_days} සැලසුම*"
            if is_si
            else f"*Purchase Order — {forecast_days}-Day Plan*",
            "",
        ]
        for idx, r in enumerate(target_df.head(20).itertuples(), start=1):
            sup_txt = f" ({r.supplier})" if hasattr(r, "supplier") and pd.notna(r.supplier) else ""
            lines.append(f"{idx}. {r.product}{sup_txt} — {int(r.order_qty):,} units")
        tot_cost = float(target_df.head(20)["est_order_cost_lkr"].sum())
        if tot_cost > 0:
            lines.append("")
            lines.append(
                f"ඇස්තමේන්තු මුළු වියදම: රු. {tot_cost:,.0f}"
                if is_si
                else f"Est. Total: LKR {tot_cost:,.0f}"
            )
        return "\n".join(lines) + footer

    # 2. Overstock / clearance request
    if any(k in msg_low for k in ("overstock", "discount", "clear", "අතිරික්ත", "විකුණන්න", "හිරවෙලා")):
        if over_df.empty:
            return (
                "දැනට ඔබේ තොගයේ අතිරික්ත (Overstock) භාණ්ඩ හඳුනාගෙන නොමැත — තොග මට්ටම සමතුලිතයි."
                if is_si
                else "No overstocked items are currently detected — your stock levels look balanced."
            ) + footer
        if cost_col in over_df.columns:
            over_df["tied_val"] = over_df["current_stock"] * over_df[cost_col]
            over_df = over_df.sort_values("tied_val", ascending=False)
        else:
            over_df["tied_val"] = 0.0
        total_tied = float(over_df["tied_val"].sum())
        lines = [
            f"**අතිරික්ත තොග ({len(over_df)} items | හිරවී ඇති මුදල: රු. {total_tied:,.0f})**"
            if is_si
            else f"**Overstocked Items ({len(over_df)} items | Tied-up Capital: LKR {total_tied:,.0f})**",
            "",
        ]
        for r in over_df.head(12).itertuples():
            cov = f"{r.days_of_stock_left:.0f}d" if has_stock and pd.notna(r.days_of_stock_left) else "N/A"
            val_txt = f" | රු. {r.tied_val:,.0f}" if r.tied_val > 0 else ""
            lines.append(
                f"- **{r.product}** — තොගය: {int(r.current_stock):,} | දින {forecast_days} ඉල්ලුම: {int(r.predicted_sales):,} | Cover: {cov}{val_txt}"
                if is_si
                else f"- **{r.product}** — Stock: {int(r.current_stock):,} | {forecast_days}d Demand: {int(r.predicted_sales):,} | Cover: {cov} | LKR {r.tied_val:,.0f}"
            )
        lines.append("")
        if is_si:
            lines.extend([
                "**ඉක්මනින් විකුණගැනීමට කළ හැකි පියවර:**",
                "- මේ භාණ්ඩ සඳහා නව ඇණවුම් තාවකාලිකව නවත්වන්න.",
                "- වැඩියෙන්ම අලෙවි වන භාණ්ඩ සමඟ **Combo / Bundle offer** එකක් ලෙස ලබා දෙන්න.",
                "- සති අන්තයේ 5%–10% පොඩි වට්ටමක් (Discount) දමා කැෂියර් අසල ප්‍රදර්ශනය කරන්න.",
            ])
        else:
            lines.extend([
                "**Practical ways to clear overstock:**",
                "- Pause reorders on these SKUs until stock cover drops below 30 days.",
                "- Bundle slow movers with fast-selling essentials as value combos.",
                "- Run a short 5%–10% weekend promo and place items near checkout.",
            ])
        return "\n".join(lines) + footer

    # 3. Budget / urgent reorder prioritization
    budget = _parse_budget_lkr(user_message)
    if budget is not None or any(k in msg_low for k in ("budget", "urgent", "priority", "මුලින්ම", "හදිසි", "ලක්ෂ", "500,000")):
        pool_df = urgent_df if not urgent_df.empty else order_df
        if pool_df.empty:
            return (
                "දැනට හදිසි ඇණවුම් කිරීමට අවශ්‍ය භාණ්ඩ නොමැත."
                if is_si
                else "There are no urgent reorders required right now."
            ) + footer
        lines = []
        if budget is not None:
            spent = 0.0
            picked = []
            for r in pool_df.itertuples():
                unit_c = float(getattr(r, cost_col, 0.0) or 0.0)
                full_cost = float(r.est_order_cost_lkr or 0.0)
                qty = int(r.order_qty)
                if qty <= 0:
                    continue
                if unit_c <= 0:
                    picked.append((r.product, qty, 0.0, False))
                    continue
                if spent + full_cost <= budget:
                    spent += full_cost
                    picked.append((r.product, qty, full_cost, False))
                else:
                    rem = budget - spent
                    part_qty = int(math.floor(rem / unit_c))
                    if part_qty > 0:
                        part_cost = part_qty * unit_c
                        spent += part_cost
                        picked.append((r.product, part_qty, part_cost, True))
                    break
            lines.append(
                f"**රු. {budget:,.0f} අයවැය තුළ මුලින්ම ඇණවුම් කළ යුතු හදිසි භාණ්ඩ:**"
                if is_si
                else f"**Priority Urgent Orders within LKR {budget:,.0f} Budget:**"
            )
            lines.append("")
            for prod, qty, cost, is_part in picked:
                tag = (" (කොටසක්)" if is_si else " (partial)") if is_part else ""
                lines.append(f"- **{prod}** — {qty:,} units{tag} (LKR {cost:,.0f})")
            lines.append("")
            lines.append(
                f"**මුළු වැය වන මුදල:** රු. {spent:,.0f} | **ඉතිරි මුදල:** රු. {max(0.0, budget - spent):,.0f}"
                if is_si
                else f"**Total Allocated:** LKR {spent:,.0f} | **Remaining:** LKR {max(0.0, budget - spent):,.0f}"
            )
        else:
            tot_u = int(pool_df["order_qty"].sum())
            tot_c = float(pool_df["est_order_cost_lkr"].sum())
            lines.append(
                f"**හදිසි ඇණවුම් ලැයිස්තුව ({len(pool_df)} items | මුළු ඒකක: {tot_u:,} | ඇස්තමේන්තු වියදම: රු. {tot_c:,.0f})**"
                if is_si
                else f"**Urgent Reorder Priority ({len(pool_df)} items | {tot_u:,} units | Est. LKR {tot_c:,.0f})**"
            )
            lines.append("")
            for r in pool_df.head(15).itertuples():
                lines.append(f"- **{r.product}** — {int(r.order_qty):,} units (LKR {float(r.est_order_cost_lkr):,.0f})")
        return "\n".join(lines) + footer

    # 4. Specific product / supplier match
    matched_df = _extract_query_matched_products(rec_df, user_message)
    if not matched_df.empty:
        lines = [
            "**ගැලපෙන භාණ්ඩ විස්තර:**" if is_si else "**Matching Product Details:**",
            "",
        ]
        for r in matched_df.head(10).itertuples():
            stk = f"{int(r.current_stock):,}" if has_stock and pd.notna(r.current_stock) else "N/A"
            lines.append(
                f"- **{r.product}** — තොගය: {stk} | දින {forecast_days} ඉල්ලුම: {int(r.predicted_sales):,} | ඇණවුම: {int(r.order_qty):,} | වියදම: රු. {float(r.est_order_cost_lkr):,.0f}"
                if is_si
                else f"- **{r.product}** — Stock: {stk} | {forecast_days}d Demand: {int(r.predicted_sales):,} | Order: {int(r.order_qty):,} | Est. Cost: LKR {float(r.est_order_cost_lkr):,.0f}"
            )
        return "\n".join(lines) + footer

    # 5. General shop overview (including top sellers)
    top_demand = rec_df.nlargest(8, "predicted_sales")
    tot_units = int(rec_df["order_qty"].sum())
    tot_budget = float(rec_df["est_order_cost_lkr"].sum())
    lines = [
        f"**කඩේ තොග සාරාංශය (දින {forecast_days} සැලසුම)**"
        if is_si
        else f"**Shop Inventory Summary ({forecast_days}-Day Plan)**",
        f"- හදිසි ඇණවුම්: **{len(urgent_df)}** | අතිරික්ත තොග: **{len(over_df)}**"
        if is_si
        else f"- Urgent Reorders: **{len(urgent_df)}** | Overstocked: **{len(over_df)}**",
        f"- මුළු ඇණවුම් ඒකක: **{tot_units:,}** | ඇස්තමේන්තු වියදම: **රු. {tot_budget:,.0f}**"
        if is_si
        else f"- Total Recommended Order: **{tot_units:,} units** | Est. Budget: **LKR {tot_budget:,.0f}**",
        "",
        "**වැඩියෙන්ම ඉල්ලුම ඇති භාණ්ඩ (Top Sellers):**" if is_si else "**Top Projected Demand Items:**",
    ]
    for r in top_demand.itertuples():
        lines.append(
            f"- **{r.product}** — දින {forecast_days} ඉල්ලුම: {int(r.predicted_sales):,} | ඇණවුම: {int(r.order_qty):,}"
            if is_si
            else f"- **{r.product}** — {forecast_days}d Demand: {int(r.predicted_sales):,} | Order: {int(r.order_qty):,}"
        )
    return "\n".join(lines) + footer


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
    api_keys = _parse_api_keys(api_key)
    inventory_context = _build_compact_inventory_context(
        rec_df,
        audit_report,
        forecast_days,
        safety_stock_pct,
        has_stock,
        user_message=user_message,
    )

    # Filter out old busy/error notices from chat history so they never pollute prompts
    clean_history = []
    for msg in chat_history[-6:]:
        c_txt = str(msg.get("content", "")).strip()
        if not c_txt or msg.get("is_notice"):
            continue
        if "කාර්යබහුලයි" in c_txt or "temporarily busy" in c_txt.lower():
            continue
        clean_history.append({"role": msg.get("role", "user"), "content": c_txt})

    # Fast in-memory response cache (greatly protects free-tier quota for repeat/quick questions)
    hist_sig = "|".join(m["content"][:80] for m in clean_history[-2:])
    cache_sig = hashlib.sha256(
        f"{reply_language}||{user_message.strip().lower()}||{hist_sig}||{inventory_context}".encode("utf-8")
    ).hexdigest()
    if cache_sig in _RESPONSE_CACHE:
        return _RESPONSE_CACHE[cache_sig]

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
    for msg in clean_history:
        hist_role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=hist_role, parts=[types.Part.from_text(text=msg["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

    def _save_cache(reply_text: str) -> str:
        if len(_RESPONSE_CACHE) >= _MAX_CACHE_ENTRIES:
            _RESPONSE_CACHE.pop(next(iter(_RESPONSE_CACHE)))
        _RESPONSE_CACHE[cache_sig] = reply_text
        return reply_text

    # Layer 1: Gemini API with multi-key rotation, thinking-budget cap, and smart cooldown fallback
    saw_transient = False
    for key_idx, clean_key in enumerate(api_keys):
        client = genai.Client(api_key=clean_key)
        cache_key = clean_key[-8:]
        base_models = _discover_available_models(client, cache_key)

        models_to_try = [m for m in base_models if m not in _DEAD_MODELS]
        cached_winner = _WORKING_MODEL_CACHE.get(cache_key)
        if cached_winner and cached_winner not in _DEAD_MODELS:
            models_to_try = [cached_winner] + [m for m in models_to_try if m != cached_winner]

        now = time.time()
        ready_models = [m for m in models_to_try if _MODEL_COOLDOWN_UNTIL.get(f"{cache_key}:{m}", 0.0) <= now]
        cooling_models = [m for m in models_to_try if m not in ready_models]
        ordered_candidates = (ready_models + cooling_models)[:5]

        key_invalid = False
        for attempt in range(2):
            if attempt == 1:
                if not saw_transient or key_invalid:
                    break
                time.sleep(1.5)

            for model_name in ordered_candidates:
                if model_name in _DEAD_MODELS:
                    continue
                try:
                    gen_cfg = _build_gen_config(system_instruction, model_name, use_thinking_cap=True)
                    response = _run_with_timeout(
                        lambda m=model_name, cfg=gen_cfg: client.models.generate_content(
                            model=m,
                            contents=contents,
                            config=cfg,
                        ),
                        timeout_sec=24.0,
                    )
                    reply_txt = _extract_response_text(response)
                    if reply_txt:
                        _WORKING_MODEL_CACHE[cache_key] = model_name
                        _MODEL_COOLDOWN_UNTIL.pop(f"{cache_key}:{model_name}", None)
                        return _save_cache(reply_txt)
                except Exception as e:
                    err_lower = str(e).lower()

                    # If a model rejects thinking_config, immediately retry without it
                    if "thinking" in err_lower and ("invalid" in err_lower or "400" in err_lower or "unknown" in err_lower):
                        _NO_THINKING_CONFIG_MODELS.add(model_name)
                        try:
                            gen_cfg = _build_gen_config(system_instruction, model_name, use_thinking_cap=False)
                            response = _run_with_timeout(
                                lambda m=model_name, cfg=gen_cfg: client.models.generate_content(
                                    model=m,
                                    contents=contents,
                                    config=cfg,
                                ),
                                timeout_sec=24.0,
                            )
                            reply_txt = _extract_response_text(response)
                            if reply_txt:
                                _WORKING_MODEL_CACHE[cache_key] = model_name
                                return _save_cache(reply_txt)
                        except Exception as inner_e:
                            e = inner_e
                            err_lower = str(e).lower()

                    if _is_bad_key_error(e):
                        key_invalid = True
                        break
                    elif _is_dead_model_error(e):
                        _DEAD_MODELS.add(model_name)
                        if _WORKING_MODEL_CACHE.get(cache_key) == model_name:
                            _WORKING_MODEL_CACHE.pop(cache_key, None)
                    elif _is_transient_error(e):
                        saw_transient = True
                        _MODEL_COOLDOWN_UNTIL[f"{cache_key}:{model_name}"] = time.time() + 60.0
                        if _WORKING_MODEL_CACHE.get(cache_key) == model_name:
                            _WORKING_MODEL_CACHE.pop(cache_key, None)
                    continue

            if key_invalid:
                break

    # Layer 2: Optional free Groq Cloud backup (if GROQ_API_KEY is configured in Streamlit Secrets)
    groq_reply = _call_groq_backup(system_instruction, clean_history, user_message)
    if groq_reply:
        return _save_cache(groq_reply)

    # Layer 3: Zero-error deterministic local fallback (exact numbers directly from rec_df)
    return _build_local_data_fallback(
        rec_df=rec_df,
        audit_report=audit_report,
        user_message=user_message,
        forecast_days=forecast_days,
        has_stock=has_stock,
        reply_language=reply_language,
    )