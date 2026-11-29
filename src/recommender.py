import math
from pathlib import Path
import pandas as pd


HOLIDAY_SI_MAP = {
    "Avurudu Season": "අවුරුදු සමය",
    "Vesak Season": "වෙසක් සමය",
    "Christmas & Year-End": "නත්තල් සහ වසර අවසාන සමය",
    "New School Term": "අලුත් පාසල් වාර ආරම්භය",
}


def _build_explanations(
    status_code: str,
    fc: dict,
    current_stock: float,
    order_qty: int,
    days_left: float,
    unit_price: float,
) -> tuple[str, str]:
    reasons_en = []
    reasons_si = []

    if status_code == "NEW_ITEM":
        days_hist = fc["history_days"]
        en = (
            f"Only {days_hist} days of sales history available (need 28+ days for AI forecast). "
            f"Estimate is based on recent daily average — monitor closely."
        )
        si = (
            f"දැනට ඇත්තේ දින {days_hist}ක විකුණුම් දත්ත පමණි (AI අනාවැකියට අවම දින 28ක් අවශ්‍යයි). "
            f"මෑත දෛනික සාමාන්‍යය අනුව ඇස්තමේන්තු කර ඇත — අවධානයෙන් බලන්න."
        )
        return en, si

    if fc["active_holidays"] and fc["holiday_impact_units"] >= 5:
        h_en = ", ".join(fc["active_holidays"])
        h_si = ", ".join(HOLIDAY_SI_MAP.get(h, h) for h in fc["active_holidays"])
        extra = int(round(fc["holiday_impact_units"]))
        reasons_en.append(f"Upcoming {h_en} expected to add ~{extra} extra units")
        reasons_si.append(f"ඉදිරි {h_si} නිසා අමතර units ~{extra}ක ඉල්ලුමක් අපේක්ෂා කෙරේ")

    trend_pct = fc["trend_change_pct"]
    if trend_pct >= 5.0:
        reasons_en.append(f"Demand is rising (+{trend_pct}% recent trend)")
        reasons_si.append(f"විකුණුම් ඉල්ලුම වැඩි වෙමින් පවතී (+{trend_pct}%)")
    elif trend_pct <= -5.0:
        reasons_en.append(f"Demand is falling ({trend_pct}% recent trend)")
        reasons_si.append(f"විකුණුම් ඉල්ලුම පහත වැටෙමින් පවතී ({trend_pct}%)")

    if status_code == "FORECAST_ONLY":
        reasons_en.append("No Current Stock column provided — showing full predicted demand + safety buffer")
        reasons_si.append("දැනට Stock දත්ත ලබා දී නොමැත — අපේක්ෂිත ඉල්ලුම + ආරක්ෂිත තොගය පෙන්වා ඇත")
    elif status_code in ("URGENT_ORDER", "ORDER_SOON"):
        d_int = max(0, int(round(days_left)))
        reasons_en.append(f"Current stock ({int(current_stock)}) lasts only ~{d_int} days")
        reasons_si.append(f"දැනට ඇති තොගය ({int(current_stock)}) දින ~{d_int}කට පමණක් ප්‍රමාණවත්")
    elif status_code == "OVERSTOCK":
        months_cover = round(days_left / 30, 1) if days_left < 900 else 12.0
        tied_cash = int(round(current_stock * unit_price))
        if tied_cash > 0:
            reasons_en.append(
                f"Stock covers ~{months_cover} months (LKR {tied_cash:,} tied up) — avoid reordering or run a discount"
            )
            reasons_si.append(
                f"මාස ~{months_cover}කට ප්‍රමාණවත් තොග ගොඩගැසී ඇත (රු. {tied_cash:,}ක් හිරවී ඇත) — අලුතින් ගේන්න එපා / Discount එකක් දාන්න"
            )
        else:
            reasons_en.append(f"Stock covers ~{months_cover} months — avoid reordering")
            reasons_si.append(f"මාස ~{months_cover}කට තොග ප්‍රමාණවත් — අලුතින් ඇණවුම් නොකරන්න")
    else:
        reasons_en.append("Current stock comfortably covers next month's predicted demand")
        reasons_si.append("ඉදිරි මාසයේ අපේක්ෂිත විකුණුම් සඳහා දැනට ඇති තොගය ප්‍රමාණවත්")

    return " • ".join(reasons_en), " • ".join(reasons_si)


def generate_recommendations(
    product_meta_df: pd.DataFrame,
    forecasts_dict: dict[str, dict],
    safety_stock_pct: float = 15.0,
    forecast_days: int = 30,
    has_stock_data: bool = True,
) -> pd.DataFrame:
    rows = []

    priority_rank = {
        "URGENT_ORDER": 1,
        "ORDER_SOON": 2,
        "FORECAST_ONLY": 2,
        "OVERSTOCK": 3,
        "NEW_ITEM": 4,
        "HEALTHY": 5,
    }

    for _, meta_row in product_meta_df.iterrows():
        prod = meta_row["product"]
        current_stock = float(meta_row["current_stock"]) if has_stock_data else 0.0
        unit_price = float(meta_row["unit_price"])

        fc = forecasts_dict.get(prod)
        if not fc:
            continue

        predicted_sales = int(fc["predicted_next_sales"])
        safety_stock = math.ceil(predicted_sales * (safety_stock_pct / 100.0))
        target_stock = predicted_sales + safety_stock
        order_qty = max(0, math.ceil(target_stock - current_stock))
        est_order_cost = round(order_qty * unit_price, 2)

        daily_rate = predicted_sales / max(1, forecast_days)
        days_left = round(current_stock / daily_rate, 1) if (has_stock_data and daily_rate > 0) else 999.0

        if fc["status"] == "insufficient_data":
            status_code = "NEW_ITEM"
            action_en = f"Monitor (Est. Need: {order_qty})" if order_qty > 0 else "Monitor New Item"
            action_si = f"නිරීක්ෂණය කරන්න (ඇස්තමේන්තු: {order_qty})" if order_qty > 0 else "අලුත් භාණ්ඩය නිරීක්ෂණය කරන්න"
        elif not has_stock_data:
            status_code = "FORECAST_ONLY"
            action_en = f"📦 Target Stock: {target_stock:,} units"
            action_si = f"📦 අවශ්‍ය තොගය: Units {target_stock:,}"
        elif order_qty > 0 and days_left <= 10:
            status_code = "URGENT_ORDER"
            action_en = f"🔴 Urgent: Order {order_qty:,} units"
            action_si = f"🔴 වහාම Units {order_qty:,}ක් Order කරන්න"
        elif order_qty > 0:
            status_code = "ORDER_SOON"
            action_en = f"🟠 Order {order_qty:,} units"
            action_si = f"🟠 Units {order_qty:,}ක් Order කරන්න"
        elif (current_stock > predicted_sales * 2.0) or (
            fc["trend_change_pct"] <= -10.0 and current_stock > predicted_sales
        ):
            status_code = "OVERSTOCK"
            action_en = "🟡 Overstock: Reduce / Discount"
            action_si = "🟡 Stock වැඩියි: අඩු කරන්න / Discount"
        else:
            status_code = "HEALTHY"
            action_en = "🟢 Stock Healthy"
            action_si = "🟢 Stock ප්‍රමාණවත්"

        reason_en, reason_si = _build_explanations(
            status_code=status_code,
            fc=fc,
            current_stock=current_stock,
            order_qty=order_qty,
            days_left=days_left,
            unit_price=unit_price,
        )

        rows.append({
            "priority": priority_rank[status_code],
            "status_code": status_code,
            "product": prod,
            "current_stock": int(current_stock) if has_stock_data else None,
            "last_30d_actual": int(fc["last_30d_actual"]),
            "predicted_sales": predicted_sales,
            "safety_stock": safety_stock,
            "order_qty": order_qty,
            "unit_price": unit_price,
            "est_order_cost_lkr": est_order_cost,
            "days_of_stock_left": days_left if (has_stock_data and days_left < 900) else None,
            "trend_change_pct": fc["trend_change_pct"],
            "wape_pct": fc["wape_pct"],
            "action_en": action_en,
            "action_si": action_si,
            "reason_en": reason_en,
            "reason_si": reason_si,
        })

    rec_df = pd.DataFrame(rows)
    if not rec_df.empty:
        rec_df = rec_df.sort_values(["priority", "order_qty"], ascending=[True, False]).reset_index(drop=True)
    return rec_df