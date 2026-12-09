import re
import pandas as pd


def load_sales_file(file_obj) -> pd.DataFrame:
    name = getattr(file_obj, "name", "").lower()
    if name.endswith(".csv"):
        try:
            return pd.read_csv(file_obj)
        except UnicodeDecodeError:
            file_obj.seek(0)
            return pd.read_csv(file_obj, encoding="latin1")
    return pd.read_excel(file_obj)


def _normalize_product_name(val: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(val).strip())
    return cleaned.title()


def _clean_numeric_series(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    cleaned = (
        series.astype(str)
        .str.replace(r"(?i)\b(rs\.?|lkr|usd)\s*", "", regex=True)
        .str.replace(r"[$€£,\s]", "", regex=True)
    )
    return pd.to_numeric(cleaned, errors="coerce")


def _impute_stockout_days(
    reindexed: pd.DataFrame,
    zero_stock_dates: set,
) -> tuple[pd.DataFrame, int]:
    active_sales = reindexed.loc[reindexed["y"] > 0, "y"]
    if len(active_sales) < 14:
        return reindexed, 0
    med = float(active_sales.median())
    if med < 3.0:
        return reindexed, 0

    adjusted_mask = pd.Series(False, index=reindexed.index)

    # Confirmed stockout days where recorded stock hit 0
    if zero_stock_dates:
        confirmed = (reindexed["y"] == 0) & (reindexed["ds"].isin(zero_stock_dates))
        adjusted_mask |= confirmed

    # High-velocity items with 4+ consecutive zero-sale days (likely unrecorded stockout)
    if med >= 5.0:
        is_zero = reindexed["y"] == 0
        streak_id = (~is_zero).cumsum()
        streak_lengths = is_zero.groupby(streak_id).transform("sum")
        adjusted_mask |= is_zero & (streak_lengths >= 4)

    count = int(adjusted_mask.sum())
    if count > 0:
        reindexed = reindexed.copy()
        reindexed.loc[adjusted_mask, "y"] = round(med, 2)
    return reindexed, count


def clean_sales_data(
    raw_df: pd.DataFrame,
    column_map: dict,
    top_n_products: int | None = None,
    remove_duplicates: bool = True,
    adjust_stockouts: bool = True,
):
    df = raw_df.copy()
    original_rows = len(df)

    date_col = column_map["date"]
    prod_col = column_map["product"]
    qty_col = column_map["quantity"]
    stock_col = column_map.get("current_stock")
    price_col = column_map.get("unit_price")
    supplier_col = column_map.get("supplier")
    shelf_col = column_map.get("shelf_life")

    keep_cols = [date_col, prod_col, qty_col]
    for opt_col in (stock_col, price_col, supplier_col, shelf_col):
        if opt_col and opt_col in df.columns and opt_col not in keep_cols:
            keep_cols.append(opt_col)

    df = df[keep_cols].copy()
    df = df.dropna(subset=[date_col, prod_col, qty_col])

    if remove_duplicates:
        before_dup = len(df)
        df = df.drop_duplicates()
        duplicates_removed = before_dup - len(df)
    else:
        duplicates_removed = 0

    # Parse full timestamps first so intraday latest stock order is preserved
    df["_ts"] = pd.to_datetime(df[date_col], errors="coerce")
    invalid_dates_removed = int(df["_ts"].isna().sum())
    df = df.dropna(subset=["_ts"]).copy()
    df["ds"] = df["_ts"].dt.normalize()

    # Keep negative quantities so customer returns net out daily sales
    df["y"] = _clean_numeric_series(df[qty_col])
    invalid_qty_removed = int(df["y"].isna().sum())
    df = df.dropna(subset=["y"]).copy()
    returns_processed = int((df["y"] < 0).sum())

    # Standardize product names (case and whitespace variants)
    raw_unique = df[prod_col].astype(str).str.strip().nunique()
    df["product"] = df[prod_col].apply(_normalize_product_name)
    df = df[df["product"] != ""].copy()
    norm_unique = df["product"].nunique()
    merged_name_variants = max(0, raw_unique - norm_unique)

    if df.empty:
        empty_daily = pd.DataFrame(columns=["product", "date", "ds", "quantity", "y"])
        empty_meta = pd.DataFrame(columns=["product", "current_stock", "unit_price", "supplier", "shelf_life_days"])
        empty_audit = {
            "original_rows": int(original_rows),
            "duplicates_removed": int(duplicates_removed),
            "invalid_dates_removed": int(invalid_dates_removed),
            "invalid_qty_removed": int(invalid_qty_removed),
            "returns_processed": int(returns_processed),
            "stockout_days_adjusted": 0,
            "merged_name_variants": int(merged_name_variants),
            "date_range_start": "N/A",
            "date_range_end": "N/A",
            "unique_products": 0,
            "total_unique_products": 0,
            "final_daily_rows": 0,
            "has_stock_data": False,
            "has_supplier_data": False,
            "has_shelf_life_data": False,
        }
        return empty_daily, empty_meta, empty_audit

    # Stable chronological sort using full timestamps
    df = df.sort_values("_ts", kind="mergesort").reset_index(drop=True)

    has_stock_data = bool(stock_col and stock_col in df.columns)
    zero_stock_by_prod: dict[str, set] = {}
    if has_stock_data:
        df["_stock"] = _clean_numeric_series(df[stock_col])
        latest_stock = (
            df.dropna(subset=["_stock"])
            .groupby("product")["_stock"]
            .last()
            .clip(lower=0)
        )
        zero_rows = df[df["_stock"] <= 0]
        if not zero_rows.empty:
            for p_name, grp_z in zero_rows.groupby("product"):
                zero_stock_by_prod[str(p_name)] = set(grp_z["ds"].tolist())
    else:
        latest_stock = pd.Series(dtype=float)

    if price_col and price_col in df.columns:
        df["_price"] = _clean_numeric_series(df[price_col])
        latest_price = (
            df.dropna(subset=["_price"])
            .groupby("product")["_price"]
            .last()
            .clip(lower=0)
        )
    else:
        latest_price = pd.Series(dtype=float)

    has_supplier_data = bool(supplier_col and supplier_col in df.columns)
    if has_supplier_data:
        df["_supplier"] = df[supplier_col].astype(str).str.strip()
        valid_sup = df[df["_supplier"].ne("") & df["_supplier"].str.lower().ne("nan")]
        latest_supplier = valid_sup.groupby("product")["_supplier"].last()
    else:
        latest_supplier = pd.Series(dtype=str)

    has_shelf_life_data = bool(shelf_col and shelf_col in df.columns)
    if has_shelf_life_data:
        df["_shelf"] = _clean_numeric_series(df[shelf_col])
        latest_shelf = (
            df.dropna(subset=["_shelf"])
            .groupby("product")["_shelf"]
            .last()
            .clip(lower=1)
        )
    else:
        latest_shelf = pd.Series(dtype=float)

    # Rank products by total net volume if top_n filter is set
    total_unique_products = int(df["product"].nunique())
    if top_n_products is not None and total_unique_products > top_n_products:
        top_prods = (
            df.groupby("product")["y"]
            .sum()
            .nlargest(top_n_products)
            .index.tolist()
        )
        df = df[df["product"].isin(top_prods)].copy()

    # Aggregate daily net sales per product and fill missing calendar days with 0
    min_date = df["ds"].min()
    max_date = df["ds"].max()
    all_days = pd.date_range(min_date, max_date, freq="D")

    daily_grouped = df.groupby(["product", "ds"], as_index=False)["y"].sum()
    daily_grouped["y"] = daily_grouped["y"].clip(lower=0.0)

    daily_frames = []
    total_stockout_adjusted = 0
    for prod, grp in daily_grouped.groupby("product"):
        p_start = grp["ds"].min()
        p_days = all_days[all_days >= p_start]
        reindexed = (
            grp.set_index("ds")[["y"]]
            .reindex(p_days, fill_value=0.0)
            .reset_index()
            .rename(columns={"index": "ds"})
        )
        if adjust_stockouts:
            reindexed, adj_cnt = _impute_stockout_days(
                reindexed, zero_stock_by_prod.get(str(prod), set())
            )
            total_stockout_adjusted += adj_cnt

        reindexed["product"] = str(prod)
        reindexed["date"] = reindexed["ds"]
        reindexed["quantity"] = reindexed["y"]
        daily_frames.append(reindexed[["product", "date", "ds", "quantity", "y"]])

    daily_df = (
        pd.concat(daily_frames, ignore_index=True)
        if daily_frames
        else pd.DataFrame(columns=["product", "date", "ds", "quantity", "y"])
    )

    analyzed_products = sorted(daily_df["product"].unique().tolist())
    meta_rows = []
    for prod in analyzed_products:
        stk = float(latest_stock.get(prod, 0.0)) if has_stock_data else 0.0
        prc = float(latest_price.get(prod, 0.0))
        sup = str(latest_supplier.get(prod, "Unassigned")) if has_supplier_data else "Unassigned"
        shf = float(latest_shelf.get(prod)) if (has_shelf_life_data and prod in latest_shelf.index) else None
        meta_rows.append({
            "product": prod,
            "current_stock": round(stk, 2),
            "unit_price": round(prc, 2),
            "supplier": sup,
            "shelf_life_days": shf,
        })
    meta_df = pd.DataFrame(meta_rows)

    audit_report = {
        "original_rows": int(original_rows),
        "duplicates_removed": int(duplicates_removed),
        "invalid_dates_removed": int(invalid_dates_removed),
        "invalid_qty_removed": int(invalid_qty_removed),
        "returns_processed": int(returns_processed),
        "stockout_days_adjusted": int(total_stockout_adjusted),
        "merged_name_variants": int(merged_name_variants),
        "date_range_start": min_date.strftime("%Y-%m-%d") if pd.notna(min_date) else "N/A",
        "date_range_end": max_date.strftime("%Y-%m-%d") if pd.notna(max_date) else "N/A",
        "unique_products": len(analyzed_products),
        "total_unique_products": total_unique_products,
        "final_daily_rows": int(len(daily_df)),
        "has_stock_data": has_stock_data,
        "has_supplier_data": has_supplier_data,
        "has_shelf_life_data": has_shelf_life_data,
    }

    return daily_df, meta_df, audit_report