import math
import re
import pandas as pd

# Matches genuinely short-shelf-life items while excluding milk powder and dry goods
_PERISHABLE_RE = re.compile(
    r"\b(fresh\s+milk|yoghurt|yogurt|curd|bread|bun|pastry|cake|egg|eggs|sausage|sausages|chicken|fish|meat|paneer|tofu)\b",
    re.IGNORECASE,
)


def _round_to_pack(qty: int, pack_size: int) -> int:
    if qty <= 0:
        return 0
    if pack_size <= 1:
        return int(qty)
    return int(math.ceil(qty / pack_size) * pack_size)


def generate_recommendations(
    meta_df: pd.DataFrame,
    forecasts: dict,
    safety_stock_pct: int = 15,
    forecast_days: int = 30,
    has_stock_data: bool = True,
    lead_time_days: int = 0,
    pack_size: int = 1,
    profit_margin_pct: int = 0,
    perishable_max_days: int = 0,
) -> pd.DataFrame:
    expected_cols = [
        "product", "supplier", "current_stock", "unit_price", "unit_cost",
        "predicted_sales", "effective_horizon_days", "is_perishable",
        "order_qty", "est_order_cost_lkr", "status_code",
        "days_of_stock_left", "trend_change_pct", "wape_pct",
        "action_en", "action_si", "reason_en", "reason_si",
    ]
    if meta_df.empty:
        return pd.DataFrame(columns=expected_cols)

    margin_factor = max(0.0, min(1.0, 1.0 - (profit_margin_pct / 100.0)))
    rows = []

    for _, row in meta_df.iterrows():
        prod = row["product"]
        supplier = str(row.get("supplier", "Unassigned"))
        curr_stock = float(row.get("current_stock", 0.0))
        unit_price = float(row.get("unit_price", 0.0))
        unit_cost = round(unit_price * margin_factor, 2)

        raw_shelf = row.get("shelf_life_days", None)
        shelf_val = int(round(float(raw_shelf))) if (pd.notna(raw_shelf) and float(raw_shelf) > 0) else None

        if shelf_val is not None:
            is_perishable = shelf_val < forecast_days
            cap_days = shelf_val
        elif perishable_max_days > 0 and _PERISHABLE_RE.search(str(prod)):
            is_perishable = True
            cap_days = int(perishable_max_days)
        else:
            is_perishable = False
            cap_days = forecast_days

        effective_days = max(1, min(forecast_days, cap_days))

        fc = forecasts.get(prod, {})
        fc_df = fc.get("forecast_df", pd.DataFrame())
        status = fc.get("status", "ok")
        wape_pct = fc.get("wape_pct", None)

        if not fc_df.empty and "yhat" in fc_df.columns:
            future_df = fc_df[fc_df["actual"].isna()] if "actual" in fc_df.columns else fc_df.tail(forecast_days)
            predicted_sales = float(future_df["yhat"].clip(lower=0).sum())
        else:
            predicted_sales = 0.0

        trend_change_pct = 0.0
        if not fc_df.empty and "actual" in fc_df.columns:
            actuals = fc_df.loc[fc_df["actual"].notna(), "actual"]
            if len(actuals) >= 14:
                recent_avg = actuals.tail(7).mean()
                prev_avg = actuals.iloc[-14:-7].mean()
                if prev_avg > 0:
                    trend_change_pct = ((recent_avg - prev_avg) / prev_avg) * 100.0

        daily_rate = predicted_sales / max(1, forecast_days)
        effective_demand = daily_rate * effective_days
        lead_time_demand = daily_rate * max(0, lead_time_days)
        safety_units = effective_demand * (safety_stock_pct / 100.0)
        target_stock = effective_demand + lead_time_demand + safety_units

        if has_stock_data:
            raw_order = max(0, math.ceil(target_stock - curr_stock))
        else:
            raw_order = max(0, math.ceil(target_stock))

        order_qty = _round_to_pack(raw_order, pack_size)
        est_cost = order_qty * unit_cost

        if has_stock_data:
            days_left = (curr_stock / daily_rate) if daily_rate > 0.01 else 999.0
        else:
            days_left = 0.0

        urgent_threshold = (3 + lead_time_days) if effective_days <= 10 else (10 + lead_time_days)
        cap_note_en = f" (capped to {effective_days}d shelf life)" if (is_perishable and effective_days < forecast_days) else ""
        cap_note_si = f" (කල් ඉකුත් වීම නිසා දින {effective_days}කට සීමා කළා)" if (is_perishable and effective_days < forecast_days) else ""

        if not has_stock_data:
            status_code = "FORECAST_ONLY"
            action_en = f"Plan {order_qty:,} units"
            action_si = f"ඒකක {order_qty:,}ක් සැලසුම් කරන්න"
            reason_en = f"Projected {effective_days}d demand is {round(effective_demand):,} units (+{safety_stock_pct}% buffer){cap_note_en}."
            reason_si = f"ඉදිරි දින {effective_days} ඉල්ලුම ඒකක {round(effective_demand):,}කි (+{safety_stock_pct}% ආරක්ෂිත තොගය සමඟ){cap_note_si}."
        elif status == "insufficient_data" and curr_stock > 0 and daily_rate < 0.2:
            status_code = "NEW_ITEM"
            action_en = "Monitor new item"
            action_si = "නව භාණ්ඩය නිරීක්ෂණය කරන්න"
            reason_en = f"Limited sales history. Current stock ({int(curr_stock):,}) is being monitored."
            reason_si = f"ප්‍රමාණවත් විකුණුම් ඉතිහාසයක් නොමැත. දැනට ඇති තොගය ({int(curr_stock):,}) නිරීක්ෂණය වේ."
        elif days_left < urgent_threshold and order_qty > 0:
            status_code = "URGENT_ORDER"
            action_en = f"Order {order_qty:,} units urgently"
            action_si = f"වහාම Units {order_qty:,}ක් Order කරන්න"
            reason_en = f"Only {days_left:.0f} days of stock left ({int(curr_stock):,} units) vs {round(effective_demand):,} projected {effective_days}d demand{cap_note_en}."
            reason_si = f"දැනට ඇති තොගය ({int(curr_stock):,}) දින {days_left:.0f}කට පමණක් ප්‍රමාණවත් (දින {effective_days} ඉල්ලුම {round(effective_demand):,}){cap_note_si}."
        elif days_left > (effective_days * 2.2) and curr_stock > 20:
            status_code = "OVERSTOCK"
            action_en = "Overstocked: Discount / Bundle"
            action_si = "Stock වැඩියි: අඩු කරන්න / Discount"
            reason_en = f"Current stock ({int(curr_stock):,}) covers ~{min(days_left, 365):.0f} days. Pause reordering and promote."
            reason_si = f"දැනට ඇති තොගය ({int(curr_stock):,}) දින {min(days_left, 365):.0f}කට පමණ ප්‍රමාණවත්. නව ඇණවුම් නවතා වට්ටම් ලබා දෙන්න."
        elif order_qty > 0:
            status_code = "ORDER_SOON"
            action_en = f"Order {order_qty:,} units"
            action_si = f"Units {order_qty:,}ක් Order කරන්න"
            reason_en = f"{days_left:.0f} days cover on hand ({int(curr_stock):,}). Order {order_qty:,} to meet {effective_days}d target{cap_note_en}."
            reason_si = f"දැනට දින {days_left:.0f}ක තොග ({int(curr_stock):,}) ඇත. දින {effective_days} ඉලක්කයට ඒකක {order_qty:,}ක් අවශ්‍යයි{cap_note_si}."
        else:
            status_code = "HEALTHY"
            action_en = "Stock healthy"
            action_si = "තොගය ප්‍රමාණවත්"
            reason_en = f"On-hand stock ({int(curr_stock):,}) covers {days_left:.0f} days including safety buffer{cap_note_en}."
            reason_si = f"දැනට ඇති තොගය ({int(curr_stock):,}) ආරක්ෂිත තොගයද ඇතුළුව දින {days_left:.0f}කට ප්‍රමාණවත්{cap_note_si}."

        rows.append({
            "product": prod,
            "supplier": supplier,
            "current_stock": int(round(curr_stock)),
            "unit_price": unit_price,
            "unit_cost": unit_cost,
            "predicted_sales": int(round(predicted_sales)),
            "effective_horizon_days": int(effective_days),
            "is_perishable": bool(is_perishable),
            "order_qty": int(order_qty),
            "est_order_cost_lkr": round(est_cost, 2),
            "status_code": status_code,
            "days_of_stock_left": round(min(days_left, 365.0), 1),
            "trend_change_pct": round(trend_change_pct, 1),
            "wape_pct": round(float(wape_pct), 1) if wape_pct is not None else None,
            "action_en": action_en,
            "action_si": action_si,
            "reason_en": reason_en,
            "reason_si": reason_si,
        })

    priority_map = {
        "URGENT_ORDER": 0,
        "ORDER_SOON": 1,
        "FORECAST_ONLY": 2,
        "OVERSTOCK": 3,
        "NEW_ITEM": 4,
        "HEALTHY": 5,
    }
    res_df = pd.DataFrame(rows)
    if not res_df.empty:
        res_df["_prio"] = res_df["status_code"].map(priority_map).fillna(9)
        res_df = (
            res_df.sort_values(["_prio", "est_order_cost_lkr", "predicted_sales"], ascending=[True, False, False])
            .drop(columns=["_prio"])
            .reset_index(drop=True)
        )
    return res_df