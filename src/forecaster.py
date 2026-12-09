import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import numpy as np
import pandas as pd
from prophet import Prophet

# Prophet / cmdstanpy වලින් terminal එකේ වැටෙන අනවශ්‍ය log messages නවත්වනවා
logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
logging.getLogger("prophet").setLevel(logging.WARNING)

_HOLIDAYS_CACHE: dict[tuple[int, int], pd.DataFrame] = {}


def build_sri_lanka_holidays(start_year: int, end_year: int) -> pd.DataFrame:
    """ලංකාවේ ප්‍රධාන උත්සව සහ විකුණුම් වැඩි වන කාලසීමා Prophet format එකට හදාගන්නවා."""
    key = (start_year, end_year)
    if key in _HOLIDAYS_CACHE:
        return _HOLIDAYS_CACHE[key]

    holiday_rows = []
    for year in range(start_year, end_year + 2):
        # 1. සිංහල හා හින්දු අලුත් අවුරුදු සමය (අප්‍රේල් 1 - අප්‍රේල් 15)
        holiday_rows.append({
            "holiday": "Avurudu Season",
            "ds": pd.Timestamp(year=year, month=4, day=14),
            "lower_window": -13,
            "upper_window": 1,
        })
        # 2. වෙසක් සමය (මැයි මැද)
        holiday_rows.append({
            "holiday": "Vesak Season",
            "ds": pd.Timestamp(year=year, month=5, day=15),
            "lower_window": -3,
            "upper_window": 2,
        })
        # 3. නත්තල් සහ වසර අවසාන උත්සව සමය (දෙසැම්බර් 15 - දෙසැම්බර් 31)
        holiday_rows.append({
            "holiday": "Christmas & Year-End",
            "ds": pd.Timestamp(year=year, month=12, day=25),
            "lower_window": -10,
            "upper_window": 6,
        })
        # 4. අලුත් පාසල් වාර ආරම්භය (ජනවාරි 1 - ජනවාරි 20)
        holiday_rows.append({
            "holiday": "New School Term",
            "ds": pd.Timestamp(year=year, month=1, day=5),
            "lower_window": -4,
            "upper_window": 15,
        })

    df_h = pd.DataFrame(holiday_rows)
    _HOLIDAYS_CACHE[key] = df_h
    return df_h


def _calculate_wape(actual: np.ndarray, predicted: np.ndarray) -> float | None:
    """Retail forecasting සඳහා සුදුසු WAPE % (Weighted Absolute Percentage Error) ගණනය කරනවා."""
    total_actual = np.sum(actual)
    if total_actual <= 0:
        return None
    wape = (np.sum(np.abs(actual - predicted)) / total_actual) * 100
    return round(float(wape), 1)


def forecast_single_product(
    product_df: pd.DataFrame,
    forecast_days: int = 30,
    min_history_days: int = 28,
    evaluate_accuracy: bool = True,
) -> dict:
    """
    එක් භාණ්ඩයක දෛනික sales data අරගෙන ඉදිරි දින ගණන (default: 30) සඳහා sales predict කරනවා.
    Explainability (Step 4) සහ Charts (Step 5) වලට අවශ්‍ය සියලුම signals return කරනවා.
    """
    product_name = str(product_df["product"].iloc[0])
    df_p = product_df.sort_values("date").copy()
    history_days = len(df_p)

    # පසුගිය දින 30 තුළ ඇත්තටම විකුණුණු ප්‍රමාණය
    last_30d_actual = int(df_p["quantity"].tail(min(30, history_days)).sum())

    # 1. Cold-Start පරීක්ෂාව: දින 28කට අඩු නම් Prophet run නොකර ආරක්ෂිත ඇස්තමේන්තුවක් දෙනවා
    if history_days < min_history_days:
        avg_daily = float(df_p["quantity"].mean())
        est_next = int(round(avg_daily * forecast_days))
        return {
            "product": product_name,
            "status": "insufficient_data",
            "history_days": history_days,
            "last_30d_actual": last_30d_actual,
            "predicted_next_sales": est_next,
            "predicted_lower": int(round(est_next * 0.7)),
            "predicted_upper": int(round(est_next * 1.3)),
            "trend_change_pct": 0.0,
            "holiday_impact_units": 0.0,
            "active_holidays": [],
            "wape_pct": None,
            "forecast_df": df_p[["date", "quantity"]].rename(columns={"date": "ds", "quantity": "actual"}),
        }

    # 2. Prophet වලට අවශ්‍ය 'ds' (date) සහ 'y' (quantity) columns සකස් කිරීම
    prophet_df = df_p[["date", "quantity"]].rename(columns={"date": "ds", "quantity": "y"})
    start_year = int(prophet_df["ds"].dt.year.min())
    end_year = int(prophet_df["ds"].dt.year.max())
    holidays_df = build_sri_lanka_holidays(start_year, end_year)

    # අවුරුද්දකට වඩා data තියෙනවා නම් විතරක් yearly seasonality on කරනවා
    use_yearly = history_days >= 365

    # 3. Accuracy පරීක්ෂාව (Backtesting): uncertainty_samples=0 සහ test_df[["ds"]] පමණක් predict කිරීමෙන් 10x වේගවත් වේ
    wape_pct = None
    if evaluate_accuracy and history_days >= 120:
        train_df = prophet_df.iloc[:-forecast_days]
        test_df = prophet_df.iloc[-forecast_days:]

        eval_model = Prophet(
            yearly_seasonality=len(train_df) >= 365,
            weekly_seasonality=True,
            daily_seasonality=False,
            holidays=holidays_df,
            changepoint_prior_scale=0.05,
            uncertainty_samples=0,
        )
        eval_model.fit(train_df)
        eval_pred = eval_model.predict(test_df[["ds"]])
        y_pred_eval = np.clip(eval_pred["yhat"].values, 0, None)
        wape_pct = _calculate_wape(test_df["y"].values, y_pred_eval)

    # 4. සම්පූර්ණ data ටිකෙන් Final Model එක train කරලා ඉදිරි දින predict කිරීම
    model = Prophet(
        yearly_seasonality=use_yearly,
        weekly_seasonality=True,
        daily_seasonality=False,
        holidays=holidays_df,
        changepoint_prior_scale=0.05,
        uncertainty_samples=100,
    )
    model.fit(prophet_df)

    future = model.make_future_dataframe(periods=forecast_days)
    forecast = model.predict(future)

    # ඍණ විකුණුම් අනාවැකි 0 ට සීමා කිරීම
    forecast["yhat"] = forecast["yhat"].clip(lower=0)
    forecast["yhat_lower"] = forecast["yhat_lower"].clip(lower=0)
    forecast["yhat_upper"] = forecast["yhat_upper"].clip(lower=0)

    # ඉදිරි දින (future) සහ පසුගිය දින 60 (recent) වෙන් කරගැනීම
    future_only = forecast.tail(forecast_days)
    recent_past = forecast.iloc[-(forecast_days + 60):-forecast_days]

    predicted_next_sales = int(round(future_only["yhat"].sum()))
    predicted_lower = int(round(future_only["yhat_lower"].sum()))
    predicted_upper = int(round(future_only["yhat_upper"].sum()))

    # 5. Explainability Signals ලබාගැනීම (Trend එකයි Holiday බලපෑමයි)
    past_trend_mean = float(recent_past["trend"].mean())
    future_trend_mean = float(future_only["trend"].mean())
    if past_trend_mean > 0.1:
        trend_change_pct = round(((future_trend_mean - past_trend_mean) / past_trend_mean) * 100, 1)
    else:
        trend_change_pct = 0.0

    # ඉදිරි දින ඇතුළේ ලංකාවේ උත්සව දින වලින් එන අමතර ඉල්ලුම
    holiday_impact_units = 0.0
    active_holidays = []
    if "holidays" in future_only.columns:
        holiday_impact_units = round(float(future_only["holidays"].sum()), 1)
        for h_name in holidays_df["holiday"].unique():
            if h_name in future_only.columns and future_only[h_name].abs().sum() > 0.5:
                active_holidays.append(h_name)

    # Chart එක අඳින්න පහසු වෙන්න Actual + Forecast එකම DataFrame එකකට එකතු කිරීම
    chart_df = forecast[["ds", "yhat", "yhat_lower", "yhat_upper", "trend"]].merge(
        prophet_df.rename(columns={"y": "actual"}), on="ds", how="left"
    )

    return {
        "product": product_name,
        "status": "ok",
        "history_days": history_days,
        "last_30d_actual": last_30d_actual,
        "predicted_next_sales": predicted_next_sales,
        "predicted_lower": predicted_lower,
        "predicted_upper": predicted_upper,
        "trend_change_pct": trend_change_pct,
        "holiday_impact_units": holiday_impact_units,
        "active_holidays": active_holidays,
        "wape_pct": wape_pct,
        "forecast_df": chart_df,
    }


def forecast_all_products(
    daily_df: pd.DataFrame,
    forecast_days: int = 30,
    min_history_days: int = 28,
    evaluate_accuracy: bool = True,
    max_workers: int = 2,
    progress_callback=None,
) -> dict[str, dict]:
    """
    ThreadPoolExecutor පාවිච්චි කරලා භාණ්ඩ කිහිපයක් එකපාර (Parallel) forecast කරනවා.
    Streamlit Cloud වැනි 1-2 vCPU පරිසරවල CPU thrashing නවත්වන්න workers 2කට සීමා කර ඇත.
    """
    groups = [(prod, grp.copy()) for prod, grp in daily_df.groupby("product")]
    total = len(groups)
    results = {}

    if total == 0:
        return results

    completed = 0
    workers = min(max_workers, 2, total)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_prod = {
            executor.submit(
                forecast_single_product,
                grp,
                forecast_days,
                min_history_days,
                evaluate_accuracy,
            ): prod
            for prod, grp in groups
        }

        for future in as_completed(future_to_prod):
            prod_name = future_to_prod[future]
            results[prod_name] = future.result()
            completed += 1
            if progress_callback is not None:
                progress_callback(completed, total, prod_name)

    return results


# මේ file එක කෙලින්ම run කරලා test කරන්න පුළුවන් කොටස
if __name__ == "__main__":
    import sys
    sys.path.append(str(Path(__file__).resolve().parent))
    from cleaner import clean_sales_data, load_sales_file

    sample_file = Path(__file__).resolve().parent.parent / "data" / "lanka_shop_messy_sales.xlsx"
    raw = load_sales_file(sample_file)
    daily, meta, _ = clean_sales_data(raw)

    print("Running Prophet forecasting for all products... (Please wait ~5-10 seconds)\n")
    all_forecasts = forecast_all_products(daily, forecast_days=30, evaluate_accuracy=True)

    summary_rows = []
    for prod, res in all_forecasts.items():
        summary_rows.append({
            "Product": prod,
            "Status": res["status"],
            "Last 30d": res["last_30d_actual"],
            "Next 30d Pred": res["predicted_next_sales"],
            "Trend %": res["trend_change_pct"],
            "Holiday Units": res["holiday_impact_units"],
            "WAPE Error %": res["wape_pct"],
        })

    print("=== 30-DAY SALES FORECAST SUMMARY ===")
    print(pd.DataFrame(summary_rows).to_string(index=False))