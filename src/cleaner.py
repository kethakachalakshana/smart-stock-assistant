from pathlib import Path
import numpy as np
import pandas as pd


DEFAULT_COLUMN_MAP = {
    "date": "Sale Date",
    "product": "Item Name",
    "quantity": "Qty Sold",
    "current_stock": "Current Stock",
    "unit_price": "Unit Price (LKR)",
}


def load_sales_file(file_source) -> pd.DataFrame:
    """Excel (.xlsx/.xls) හෝ CSV file එකක් encoding errors නැතුව load කරනවා."""
    file_name = file_source.name if hasattr(file_source, "name") else str(file_source)

    if file_name.lower().endswith(".csv"):
        try:
            return pd.read_csv(file_source, low_memory=False)
        except UnicodeDecodeError:
            # ඇත්ත POS / UCI Retail CSV files වල latin1 encoding තියෙන නිසා fallback එකක්
            if hasattr(file_source, "seek"):
                file_source.seek(0)
            return pd.read_csv(file_source, encoding="latin1", low_memory=False)
    elif file_name.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(file_source)
    else:
        raise ValueError("Unsupported file format. Please upload a .csv or .xlsx file.")


def parse_mixed_dates(series: pd.Series) -> pd.Series:
    """වෙනස් date formats (YYYY-MM-DD, DD/MM/YYYY, MM/DD/YYYY HH:MM) වේගයෙන් parse කරනවා."""
    # දැනටමත් datetime නම් කෙලින්ම normalize කරනවා
    if pd.api.types.is_datetime64_any_dtype(series):
        return series.dt.normalize()

    str_series = series.astype(str).str.strip()

    # 1. ISO format (YYYY-MM-DD)
    parsed = pd.to_datetime(str_series, format="ISO8601", errors="coerce")

    # 2. DD/MM/YYYY format
    remaining = parsed.isna() & series.notna()
    if remaining.any():
        parsed.loc[remaining] = pd.to_datetime(
            str_series.loc[remaining], format="%d/%m/%Y", errors="coerce"
        )

    # 3. වෙනත් ඕනෑම format එකක් (උදා: 12/1/2010 8:26)
    still_remaining = parsed.isna() & series.notna()
    if still_remaining.any():
        parsed.loc[still_remaining] = pd.to_datetime(
            str_series.loc[still_remaining], format="mixed", dayfirst=True, errors="coerce"
        )

    return parsed.dt.normalize()


def clean_sales_data(
    raw_df: pd.DataFrame,
    column_map: dict | None = None,
    top_n_products: int | None = None,
):
    """
    ලොකු හෝ අපිරිසිදු sales DataFrame එකක් පිරිසිදු කරලා කොටස් 3ක් return කරනවා.
    top_n_products දුන්නොත්, වැඩියෙන්ම විකිණෙන භාණ්ඩ N ගණන විතරක් වේගයෙන් filter කරනවා.
    """
    col_map = column_map or DEFAULT_COLUMN_MAP
    df = raw_df.copy()

    # 1. අවම අනිවාර්ය columns 3 පරීක්ෂා කිරීම (Current Stock දැන් Optional!)
    required_keys = ["date", "product", "quantity"]
    for key in required_keys:
        src_col = col_map.get(key)
        if not src_col or src_col not in df.columns:
            raise ValueError(f"Required column '{src_col}' (for {key}) not found in file.")

    rename_dict = {col_map[k]: k for k in required_keys}

    has_stock = bool(col_map.get("current_stock") and col_map["current_stock"] in df.columns)
    if has_stock:
        rename_dict[col_map["current_stock"]] = "current_stock"

    has_price = bool(col_map.get("unit_price") and col_map["unit_price"] in df.columns)
    if has_price:
        rename_dict[col_map["unit_price"]] = "unit_price"

    df = df[list(rename_dict.keys())].rename(columns=rename_dict)

    if not has_stock:
        df["current_stock"] = 0.0
    if not has_price:
        df["unit_price"] = 0.0

    original_rows = len(df)
    raw_unique_products = df["product"].dropna().nunique()

    # 2. Duplicate rows අයින් කිරීම
    before_dedup = len(df)
    df = df.drop_duplicates()
    duplicates_removed = before_dedup - len(df)

    # 3. භාණ්ඩ නම් එකම format එකට ගැනීම
    df = df.dropna(subset=["product"])
    df["product"] = (
        df["product"]
        .astype(str)
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
        .str.title()
    )
    df = df[df["product"] != ""]
    clean_unique_products = df["product"].nunique()
    merged_name_variants = max(0, raw_unique_products - clean_unique_products)

    # 4. Dates parse කිරීම
    df["date"] = parse_mixed_dates(df["date"])
    invalid_dates_removed = int(df["date"].isna().sum())
    df = df.dropna(subset=["date"])

    # 5. Quantity, Stock, Price පිරිසිදු කිරීම
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    invalid_qty_mask = df["quantity"].isna() | (df["quantity"] <= 0)
    invalid_qty_removed = int(invalid_qty_mask.sum())
    df = df[~invalid_qty_mask]

    df["current_stock"] = pd.to_numeric(df["current_stock"], errors="coerce").fillna(0).clip(lower=0)
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce").fillna(0).clip(lower=0)

    if df.empty:
        raise ValueError("No valid sales records remained after cleaning.")

    # 6. ලොකු datasets සඳහා Top-N Products Filter කිරීම (RAM සහ Speed ආරක්ෂා කිරීම)
    total_products_after_clean = df["product"].nunique()
    if top_n_products is not None and total_products_after_clean > top_n_products:
        top_prods = (
            df.groupby("product")["quantity"]
            .sum()
            .nlargest(top_n_products)
            .index
        )
        df = df[df["product"].isin(top_prods)].copy()

    # 7. Product Metadata වෙන් කරගැනීම
    global_max_date = df["date"].max()
    df_sorted = df.sort_values("date")

    product_meta_df = (
        df_sorted.groupby("product", as_index=False)
        .agg(
            current_stock=("current_stock", "last"),
            unit_price=("unit_price", "last"),
            first_sale_date=("date", "min"),
            last_sale_date=("date", "max"),
            total_units_sold=("quantity", "sum"),
        )
    )
    product_meta_df["history_days"] = (global_max_date - product_meta_df["first_sale_date"]).dt.days + 1

    # 8. Daily Aggregation & Zero-Filling (තෝරාගත් Top N භාණ්ඩ වලට විතරක්)
    daily_sales = df.groupby(["product", "date"], as_index=False)["quantity"].sum()

    filled_frames = []
    for prod, grp in daily_sales.groupby("product"):
        prod_start = grp["date"].min()
        full_dates = pd.date_range(start=prod_start, end=global_max_date, freq="D")

        grp_reindexed = grp.set_index("date").reindex(full_dates)
        grp_reindexed.index.name = "date"
        grp_reindexed["product"] = prod
        grp_reindexed["quantity"] = grp_reindexed["quantity"].fillna(0).astype(int)
        filled_frames.append(grp_reindexed.reset_index())

    daily_df = pd.concat(filled_frames, ignore_index=True)

    # 9. Audit Report
    report = {
        "original_rows": original_rows,
        "duplicates_removed": duplicates_removed,
        "invalid_dates_removed": invalid_dates_removed,
        "invalid_qty_removed": invalid_qty_removed,
        "merged_name_variants": merged_name_variants,
        "total_unique_products": total_products_after_clean,
        "unique_products": df["product"].nunique(),
        "has_stock_data": has_stock,
        "date_range_start": df["date"].min().strftime("%Y-%m-%d"),
        "date_range_end": global_max_date.strftime("%Y-%m-%d"),
        "final_daily_rows": len(daily_df),
    }

    return daily_df, product_meta_df, report