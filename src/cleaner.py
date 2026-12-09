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


def clean_sales_data(
    raw_df: pd.DataFrame,
    column_map: dict,
    top_n_products: int | None = None,
    remove_duplicates: bool = True,
):
    df = raw_df.copy()
    original_rows = len(df)

    date_col = column_map["date"]
    prod_col = column_map["product"]
    qty_col = column_map["quantity"]
    stock_col = column_map.get("current_stock")
    price_col = column_map.get("unit_price")

    keep_cols = [date_col, prod_col, qty_col]
    if stock_col and stock_col in df.columns:
        keep_cols.append(stock_col)
    if price_col and price_col in df.columns:
        keep_cols.append(price_col)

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

    # Parse numeric quantities (handles commas/spaces cleanly)
    df["y"] = _clean_numeric_series(df[qty_col])
    invalid_qty_mask = df["y"].isna() | (df["y"] < 0)
    invalid_qty_removed = int(invalid_qty_mask.sum())
    df = df[~invalid_qty_mask].copy()

    # Standardize product names (case and whitespace variants)
    raw_unique = df[prod_col].astype(str).str.strip().nunique()
    df["product"] = df[prod_col].apply(_normalize_product_name)
    df = df[df["product"] != ""].copy()
    norm_unique = df["product"].nunique()
    merged_name_variants = max(0, raw_unique - norm_unique)

    # Stable chronological sort using full timestamps
    df = df.sort_values("_ts", kind="mergesort").reset_index(drop=True)

    has_stock_data = bool(stock_col and stock_col in df.columns)
    if has_stock_data:
        df["_stock"] = _clean_numeric_series(df[stock_col])
        latest_stock = (
            df.dropna(subset=["_stock"])
            .groupby("product")["_stock"]
            .last()
            .clip(lower=0)
        )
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

    # Rank products by total volume if top_n filter is set
    total_unique_products = int(df["product"].nunique())
    if top_n_products is not None and total_unique_products > top_n_products:
        top_prods = (
            df.groupby("product")["y"]
            .sum()
            .nlargest(top_n_products)
            .index.tolist()
        )
        df = df[df["product"].isin(top_prods)].copy()

    # Aggregate daily sales per product and fill missing calendar days with 0
    min_date = df["ds"].min()
    max_date = df["ds"].max()
    all_days = pd.date_range(min_date, max_date, freq="D")

    daily_grouped = df.groupby(["product", "ds"], as_index=False)["y"].sum()
    daily_frames = []
    for prod, grp in daily_grouped.groupby("product"):
        p_start = grp["ds"].min()
        p_days = all_days[all_days >= p_start]
        reindexed = (
            grp.set_index("ds")[["y"]]
            .reindex(p_days, fill_value=0.0)
            .reset_index()
            .rename(columns={"index": "ds"})
        )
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
        meta_rows.append({
            "product": prod,
            "current_stock": round(stk, 2),
            "unit_price": round(prc, 2),
        })
    meta_df = pd.DataFrame(meta_rows)

    audit_report = {
        "original_rows": int(original_rows),
        "duplicates_removed": int(duplicates_removed),
        "invalid_dates_removed": int(invalid_dates_removed),
        "invalid_qty_removed": int(invalid_qty_removed),
        "merged_name_variants": int(merged_name_variants),
        "date_range_start": min_date.strftime("%Y-%m-%d") if pd.notna(min_date) else "N/A",
        "date_range_end": max_date.strftime("%Y-%m-%d") if pd.notna(max_date) else "N/A",
        "unique_products": len(analyzed_products),
        "total_unique_products": total_unique_products,
        "final_daily_rows": int(len(daily_df)),
        "has_stock_data": has_stock_data,
    }

    return daily_df, meta_df, audit_report