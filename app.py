import hashlib
import html
import io
import math
import os
import re
from pathlib import Path
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.assistant import ask_inventory_assistant
from src.charts import build_budget_donut_chart, build_forecast_chart, build_stock_vs_demand_chart
from src.cleaner import clean_sales_data, load_sales_file
from src.exporters import (
    create_blank_template,
    format_whatsapp_po,
    prepare_export_df,
    render_export_popover,
    strip_leading_emoji,
)
from src.forecaster import forecast_all_products
from src.recommender import generate_recommendations
from src.ui_config import (
    APP_NAME,
    CUSTOM_CSS,
    ICON_ALERT,
    ICON_BOX,
    ICON_TREND_DOWN,
    ICON_WALLET,
    LOGO_SVG,
    MAX_CHAT_TURNS,
    TEXT,
)

st.set_page_config(
    page_title=f"{APP_NAME} — Sales & Inventory Planner",
    page_icon="S",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def _inject_client_enhancements() -> None:
    """Configure mobile zoom viewport, persistent popover close ('×'), and clean popover sliders."""
    components.html(
        r"""
        <script>
        (function () {
          try {
            const win = window.parent;
            const doc = win.document;

            // Allow pinch-to-zoom on mobile devices
            const meta = doc.querySelector('meta[name="viewport"]');
            if (meta) {
              meta.setAttribute(
                "content",
                "width=device-width, initial-scale=1.0, maximum-scale=5.0, user-scalable=yes"
              );
            }

            const VERSION = "v4";
            if (win.__spPopoverVersion === VERSION && win.__spPopoverInParentRealm === true) {
              if (typeof win.__spAttachPopoverCloseButtons === "function") {
                win.__spAttachPopoverCloseButtons();
              }
              return;
            }

            function installInParent(w, d, inParentRealm) {
              const VER = "v4";
              const STYLE_ID = "stockpulse-popover-close-style";
              const ROW_CLASS = "sp-popover-close-row";
              const BTN_CLASS = "sp-popover-close-btn";

              // Clean up any previous observers or listeners
              if (w.__spPopoverObserver) {
                try { w.__spPopoverObserver.disconnect(); } catch (_) {}
                w.__spPopoverObserver = null;
              }
              if (w.__spPopoverClickHandler) {
                try { d.removeEventListener("click", w.__spPopoverClickHandler, true); } catch (_) {}
                w.__spPopoverClickHandler = null;
              }

              if (w.__spPopoverVersion !== VER) {
                d.querySelectorAll("." + ROW_CLASS).forEach((el) => el.remove());
              }

              let style = d.getElementById(STYLE_ID);
              if (!style) {
                style = d.createElement("style");
                style.id = STYLE_ID;
                d.head.appendChild(style);
              }
              style.textContent = `
                .${ROW_CLASS} {
                  position: sticky !important;
                  top: 0 !important;
                  z-index: 9999 !important;
                  display: flex !important;
                  justify-content: flex-end !important;
                  align-items: center !important;
                  width: 100% !important;
                  margin: -4px 0 4px 0 !important;
                  padding: 0 !important;
                  background: transparent !important;
                  pointer-events: none !important;
                }
                .${BTN_CLASS} {
                  pointer-events: auto !important;
                  width: 28px !important;
                  height: 28px !important;
                  min-width: 28px !important;
                  padding: 0 !important;
                  border-radius: 999px !important;
                  border: 1px solid rgba(255, 255, 255, 0.22) !important;
                  background: rgba(15, 23, 28, 0.92) !important;
                  backdrop-filter: blur(6px) !important;
                  -webkit-backdrop-filter: blur(6px) !important;
                  color: #e2e8f0 !important;
                  font-size: 16px !important;
                  font-weight: 600 !important;
                  line-height: 1 !important;
                  display: inline-flex !important;
                  align-items: center !important;
                  justify-content: center !important;
                  cursor: pointer !important;
                  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35) !important;
                  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease !important;
                  touch-action: manipulation !important;
                }
                .${BTN_CLASS}:hover,
                .${BTN_CLASS}:active {
                  background: rgba(16, 185, 129, 0.24) !important;
                  border-color: #10b981 !important;
                  color: #ffffff !important;
                }
                /* Hide misaligned/focus-stuck min-max tick bar under popover sliders */
                [data-testid="stPopoverBody"] [data-testid="stSliderTickBar"],
                [data-testid="stPopoverBody"] [data-testid="stSliderTickBarMin"],
                [data-testid="stPopoverBody"] [data-testid="stSliderTickBarMax"],
                [data-testid="stPopoverBody"] [data-testid="stTickBar"],
                [data-testid="stPopoverBody"] [data-testid="stTickBarMin"],
                [data-testid="stPopoverBody"] [data-testid="stTickBarMax"] {
                  display: none !important;
                  visibility: hidden !important;
                  height: 0 !important;
                  margin: 0 !important;
                  padding: 0 !important;
                  overflow: hidden !important;
                }
                [data-testid="stPopoverBody"] [data-testid="stSlider"] {
                  padding-bottom: 6px !important;
                }
                /* Keep any slider tick bar outside popovers properly aligned edge-to-edge */
                [data-testid="stSliderTickBar"],
                [data-testid="stTickBar"] {
                  width: 100% !important;
                  display: flex !important;
                  justify-content: space-between !important;
                }
                @media (max-width: 640px) {
                  [data-testid="stPopoverBody"] {
                    max-width: calc(100vw - 24px) !important;
                    max-height: 78vh !important;
                    overflow-y: auto !important;
                    -webkit-overflow-scrolling: touch !important;
                  }
                }
              `;

              function closePopover(popoverBody) {
                const isOpen = () => Boolean(popoverBody && popoverBody.isConnected);

                // Release focus from any slider/input/toggle inside the popover first
                try {
                  if (
                    d.activeElement &&
                    popoverBody &&
                    popoverBody.contains(d.activeElement) &&
                    typeof d.activeElement.blur === "function"
                  ) {
                    d.activeElement.blur();
                  }
                } catch (_) {}

                // 1. Trigger BaseWeb dismissOnClickOutside cleanly on document.body
                try {
                  const outsideTarget = d.body || d.documentElement;
                  const PtrEvent = w.PointerEvent || w.MouseEvent;
                  outsideTarget.dispatchEvent(
                    new PtrEvent("pointerdown", {
                      bubbles: true,
                      cancelable: true,
                      view: w,
                      button: 0,
                      buttons: 1,
                      clientX: 0,
                      clientY: 0,
                    })
                  );
                  ["mousedown", "mouseup", "click"].forEach((evType) => {
                    outsideTarget.dispatchEvent(
                      new w.MouseEvent(evType, {
                        bubbles: true,
                        cancelable: true,
                        view: w,
                        button: 0,
                        buttons: evType === "mousedown" ? 1 : 0,
                        clientX: 0,
                        clientY: 0,
                      })
                    );
                  });
                } catch (_) {}

                // 2. Fallback: Escape keydown if still open
                w.setTimeout(() => {
                  if (!isOpen()) return;
                  try {
                    const esc = new w.KeyboardEvent("keydown", {
                      key: "Escape",
                      code: "Escape",
                      keyCode: 27,
                      which: 27,
                      bubbles: true,
                      cancelable: true,
                    });
                    d.dispatchEvent(esc);
                    w.dispatchEvent(esc);
                    if (popoverBody) popoverBody.dispatchEvent(esc);
                  } catch (_) {}
                }, 40);

                // 3. Final fallback: click the expanded popover trigger button
                w.setTimeout(() => {
                  if (!isOpen()) return;
                  const triggers = d.querySelectorAll(
                    '[data-testid="stPopover"] [aria-expanded="true"], button[data-testid="stPopoverButton"][aria-expanded="true"]'
                  );
                  triggers.forEach((el) => {
                    const btn = el.closest("button") || el.querySelector("button") || el;
                    if (btn && typeof btn.click === "function") btn.click();
                  });
                }, 110);
              }

              function attachButtons() {
                const bodies = d.querySelectorAll('[data-testid="stPopoverBody"]');
                bodies.forEach((body) => {
                  const existingRow = body.querySelector("." + ROW_CLASS);
                  if (existingRow) {
                    if (body.firstChild !== existingRow) {
                      body.insertBefore(existingRow, body.firstChild);
                    }
                    return;
                  }

                  const row = d.createElement("div");
                  row.className = ROW_CLASS;

                  const btn = d.createElement("button");
                  btn.type = "button";
                  btn.className = BTN_CLASS;
                  btn.setAttribute("aria-label", "Close");
                  btn.title = "වසන්න / Close";
                  btn.textContent = "\u00D7";

                  row.appendChild(btn);
                  body.insertBefore(row, body.firstChild);
                });
              }

              // Single delegated capture listener on document (survives all Streamlit widget reruns)
              w.__spPopoverClickHandler = function (e) {
                const target = e.target;
                const btn = target && target.closest ? target.closest("." + BTN_CLASS) : null;
                if (!btn) return;
                e.preventDefault();
                e.stopPropagation();
                const body = btn.closest('[data-testid="stPopoverBody"]');
                closePopover(body);
              };
              d.addEventListener("click", w.__spPopoverClickHandler, true);

              const observer = new w.MutationObserver(() => attachButtons());
              observer.observe(d.body, { childList: true, subtree: true });

              w.__spPopoverObserver = observer;
              w.__spAttachPopoverCloseButtons = attachButtons;
              w.__spPopoverVersion = VER;
              w.__spPopoverInParentRealm = Boolean(inParentRealm);
              attachButtons();
            }

            // Inject directly into parent window so script stays alive across all iframe rerenders
            const oldScript = doc.getElementById("stockpulse-popover-close-script");
            if (oldScript) oldScript.remove();

            const scriptEl = doc.createElement("script");
            scriptEl.id = "stockpulse-popover-close-script";
            scriptEl.textContent = "(" + installInParent.toString() + ")(window, document, true);";
            doc.head.appendChild(scriptEl);

            // Safety fallback if CSP blocks parent script injection
            if (win.__spPopoverVersion !== VERSION || !win.__spPopoverInParentRealm) {
              installInParent(win, doc, false);
            }
          } catch (err) {
            // Silently ignore if iframe sandboxing restricts parent DOM access
          }
        })();
        </script>
        """,
        height=0,
        width=0,
    )


_inject_client_enhancements()


def _get_gemini_api_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return str(st.secrets["GEMINI_API_KEY"])
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "")


def _diagnose_file_read_error(file_name: str, err_text: str, lang: str) -> str:
    low = (err_text or "").lower()
    is_si = lang == "සිංහල"

    if any(k in low for k in ("emptydataerror", "no columns to parse", "empty file", "0 bytes")):
        return (
            f"**`{file_name}` හිස් file එකකි (Empty File):** මෙම file එක තුළ කිසිදු දත්තයක් හෝ තීරුවක් හමු නොවීය."
            if is_si
            else f"**`{file_name}` is empty:** No rows or columns were found inside this file."
        )
    if any(k in low for k in ("encrypted", "password", "decryption")):
        return (
            f"**`{file_name}` Password-Protected file එකකි:** කරුණාකර Excel වලින් password ආරක්ෂාව ඉවත් කර නැවත upload කරන්න."
            if is_si
            else f"**`{file_name}` is password-protected:** Please remove the Excel password protection and upload again."
        )
    if any(k in low for k in ("utf-8", "codec", "decode", "unicodedecodeerror")):
        return (
            f"**`{file_name}` හි අකුරු Format (Encoding) ගැටලුවක් ඇත:** CSV file එක Excel වලින් open කර **CSV UTF-8** හෝ **Excel Workbook (.xlsx)** ලෙස save කර නැවත upload කරන්න."
            if is_si
            else f"**`{file_name}` has an unsupported text encoding:** Open it in Excel and save as **CSV UTF-8** or **Excel (.xlsx)**, then re-upload."
        )
    if any(k in low for k in ("badzipfile", "not a zip", "zipfile", "bof", "corrupt", "unsupported format", "cannot be determined")):
        return (
            f"**`{file_name}` කියවිය නොහැක (Corrupted හෝ වැරදි file format එකකි):** මෙය සැබෑ `.xlsx` / `.xls` / `.csv` file එකක් නොවීමට හෝ හානි වී තිබීමට ඉඩ ඇත. Excel වලින් open කර අලුතින් `.xlsx` ලෙස Save As කර upload කරන්න."
            if is_si
            else f"**`{file_name}` could not be read (corrupted or unsupported format):** The file may be damaged or not a genuine `.xlsx`/`.xls`/`.csv` file. Re-save it as a fresh `.xlsx` in Excel and try again."
        )
    if any(k in low for k in ("parsererror", "tokenizing", "expected", "delimiter")):
        return (
            f"**`{file_name}` හි CSV ව්‍යුහය කැඩී ඇත (Broken CSV format):** සමහර පේළි වල තීරු ගණන වෙනස් හෝ වැරදි commas/quotes ඇත. Excel වලින් open කර `.xlsx` ලෙස save කර upload කරන්න."
            if is_si
            else f"**`{file_name}` has malformed CSV rows:** Some lines have mismatched columns or broken quotes. Open it in Excel, save as `.xlsx`, and re-upload."
        )

    short_err = err_text[:180]
    return (
        f"**`{file_name}` කියවීමට නොහැකි විය:** වලංගු CSV හෝ Excel (`.xlsx`) sales file එකක් දැයි පරීක්ෂා කරන්න. (`{short_err}`)"
        if is_si
        else f"**Could not read `{file_name}`:** Please verify it is a valid CSV or Excel (`.xlsx`) sales file. (`{short_err}`)"
    )


def _inspect_date_series(series: pd.Series) -> tuple[int, int, int]:
    """Return (sample_size, valid_date_count, unique_valid_days)."""
    non_null = series.dropna()
    if non_null.empty:
        return 0, 0, 0

    sample = non_null.head(5000)
    if pd.api.types.is_datetime64_any_dtype(sample):
        valid_dates = sample[(sample.dt.year >= 1990) & (sample.dt.year <= 2100)]
        return len(sample), len(valid_dates), int(valid_dates.dt.normalize().nunique())

    if pd.api.types.is_bool_dtype(sample):
        return len(sample), 0, 0

    if pd.api.types.is_numeric_dtype(sample):
        nums = pd.to_numeric(sample, errors="coerce").dropna()
        if nums.empty:
            return len(sample), 0, 0
        is_yyyymmdd = nums.between(19900101, 20991231) & (nums % 1 == 0)
        if is_yyyymmdd.mean() < 0.5:
            return len(sample), 0, 0
        parsed = pd.to_datetime(nums.astype(int).astype(str), format="%Y%m%d", errors="coerce")
        valid_dates = parsed.dropna()
        return len(sample), len(valid_dates), int(valid_dates.dt.normalize().nunique())

    str_sample = sample.astype(str).str.strip()
    try:
        parsed = pd.to_datetime(str_sample, errors="coerce", format="mixed")
    except (TypeError, ValueError):
        parsed = pd.to_datetime(str_sample, errors="coerce")
    valid_mask = parsed.notna() & (parsed.dt.year >= 1990) & (parsed.dt.year <= 2100)
    valid_dates = parsed[valid_mask]
    return len(sample), len(valid_dates), int(valid_dates.dt.normalize().nunique())


def _inspect_quantity_series(series: pd.Series) -> tuple[int, int, int]:
    """Return (sample_size, numeric_count, positive_count)."""
    non_null = series.dropna()
    if non_null.empty:
        return 0, 0, 0

    sample = non_null.head(5000)
    if pd.api.types.is_bool_dtype(sample):
        return len(sample), 0, 0

    if pd.api.types.is_numeric_dtype(sample):
        nums = pd.to_numeric(sample, errors="coerce")
    else:
        cleaned = (
            sample.astype(str)
            .str.replace(",", "", regex=False)
            .str.replace(r"(?i)\b(lkr|rs\.?|usd|units?|pcs|nos)\b", "", regex=True)
            .str.strip()
        )
        nums = pd.to_numeric(cleaned, errors="coerce")

    return len(sample), int(nums.notna().sum()), int((nums > 0).sum())


def _auto_detect_columns(raw_df: pd.DataFrame) -> dict[str, int | None]:
    """Automatically detect required and optional columns using both header names and actual data values."""
    sample_df = raw_df.head(500)
    cols = list(sample_df.columns)
    n_cols = len(cols)

    profiles = []
    for idx, col_name in enumerate(cols):
        series = sample_df.iloc[:, idx]
        non_null = series.dropna()
        n_non_null = len(non_null)
        name_low = str(col_name).strip().lower()
        name_norm = re.sub(r"[^a-z0-9\u0D80-\u0DFF]+", " ", name_low).strip()

        d_tot, d_val, d_days = _inspect_date_series(series)
        date_ratio = d_val / max(1, d_tot)

        q_tot, q_num, q_pos = _inspect_quantity_series(series)
        num_ratio = q_num / max(1, q_tot)
        pos_ratio = q_pos / max(1, q_tot)

        has_decimals = False
        is_sequential_id = False
        if num_ratio >= 0.6 and n_non_null > 0:
            nums = pd.to_numeric(
                series.astype(str).str.replace(",", "", regex=False), errors="coerce"
            ).dropna()
            if not nums.empty:
                has_decimals = bool(((nums % 1).abs() > 1e-6).mean() > 0.15)
                if len(nums) >= 10:
                    diffs = nums.diff().dropna()
                    is_sequential_id = bool((diffs == 1).mean() > 0.85)

        is_text = (n_non_null > 0) and (date_ratio < 0.3) and (num_ratio < 0.3)
        nunique = int(non_null.astype(str).str.strip().nunique()) if n_non_null > 0 else 0
        unique_ratio = nunique / max(1, n_non_null)

        profiles.append({
            "idx": idx,
            "name_low": name_low,
            "name_norm": name_norm,
            "date_ratio": date_ratio,
            "unique_days": d_days,
            "num_ratio": num_ratio,
            "pos_ratio": pos_ratio,
            "has_decimals": has_decimals,
            "is_sequential_id": is_sequential_id,
            "is_text": is_text,
            "nunique": nunique,
            "unique_ratio": unique_ratio,
            "non_empty": n_non_null > 0,
        })

    def _has_any(p: dict, words: tuple[str, ...]) -> bool:
        return any(w in p["name_low"] or w in p["name_norm"] for w in words)

    used: set[int] = set()

    # 1. Detect DATE column (prefers valid parsed dates + date-related header; avoids ship/expiry dates)
    best_date_idx, best_date_score = 0, -999.0
    for p in profiles:
        score = p["date_ratio"] * 60.0
        if p["unique_days"] >= 2:
            score += 15.0
        if _has_any(p, ("date", "dinaya", "දිනය", "day", "time", "timestamp", "order date", "sale date", "invoice date", "txn date")):
            score += 40.0
        if _has_any(p, ("ship", "delivery", "expiry", "expire", "exp", "dob", "birth", "due")):
            score -= 30.0
        if p["date_ratio"] < 0.2:
            score -= 50.0
        if score > best_date_score:
            best_date_score = score
            best_date_idx = p["idx"]
    used.add(best_date_idx)

    # 2. Detect QUANTITY SOLD column (avoids StockQuantity, Price, IDs, Postal Codes)
    best_qty_idx, best_qty_score = min(2, n_cols - 1), -999.0
    for p in profiles:
        if p["idx"] in used:
            continue
        score = 0.0
        if p["num_ratio"] >= 0.6 and p["pos_ratio"] > 0:
            score += 35.0
        elif p["num_ratio"] < 0.3:
            score -= 60.0
        if not p["has_decimals"] and p["num_ratio"] >= 0.6:
            score += 10.0
        if p["is_sequential_id"]:
            score -= 50.0

        if _has_any(p, ("units sold", "unit sold", "qty sold", "quantity sold", "sold", "qty", "quantity", "units", "wikunu", "ප්‍රමාණය", "ගණන", "gana")):
            score += 55.0
        elif _has_any(p, ("sales", "volume", "count", "pcs", "nos")):
            score += 30.0

        if _has_any(p, ("stock", "inventory", "on hand", "balance", "closing", "opening", "price", "cost", "rate", "lkr", "mrp", "mila", "මිල", "margin", "profit", "discount", "tax", "shelf", "expiry", "life", "days", "lead", "postal", "zip", "phone", "year", "month", "row id", "order id", "product id", "customer id", "sku")):
            score -= 65.0
        if re.search(r"\bid\b", p["name_norm"]):
            score -= 45.0

        if score > best_qty_score:
            best_qty_score = score
            best_qty_idx = p["idx"]
    used.add(best_qty_idx)

    # 3. Detect PRODUCT column (prefers repeating text values + product/item headers; avoids supplier/city/customer/IDs)
    best_prod_idx, best_prod_score = min(1, n_cols - 1), -999.0
    for p in profiles:
        if p["idx"] in used:
            continue
        score = 0.0
        if p["is_text"]:
            score += 35.0
        elif p["non_empty"] and p["date_ratio"] < 0.2 and not p["is_sequential_id"]:
            score += 10.0
        if p["nunique"] >= 2 and p["unique_ratio"] <= 0.85:
            score += 15.0
        elif p["nunique"] <= 1:
            score -= 20.0

        if _has_any(p, ("product name", "item name", "product", "item", "sub category", "subcategory", "sku", "goods", "particulars", "description", "desc", "bhandaya", "භාණ්ඩය", "භාණ්ඩ")):
            score += 55.0
        elif _has_any(p, ("name", "title", "category", "model", "article")):
            score += 20.0

        if _has_any(p, ("supplier", "vendor", "distributor", "manufacturer", "customer", "client", "buyer", "cashier", "staff", "city", "region", "country", "state", "store", "branch", "address", "email", "segment", "ship", "mode", "status", "payment", "method", "invoice", "order id", "row id", "postal", "zip")):
            score -= 55.0

        if score > best_prod_score:
            best_prod_score = score
            best_prod_idx = p["idx"]
    used.add(best_prod_idx)

    # 4. Detect OPTIONAL: CURRENT STOCK
    stock_idx: int | None = None
    best_stock_score = 0.0
    for p in profiles:
        if p["idx"] in used or p["num_ratio"] < 0.6:
            continue
        score = 0.0
        if _has_any(p, ("current stock", "stock qty", "stock quantity", "stockquantity", "inventory level", "closing inventory", "on hand", "inventory", "stock", "balance", "ithiri", "තොගය", "තොග")):
            score += 65.0
        if _has_any(p, ("sold", "sales", "price", "cost", "value", "shelf", "expiry", "days", "reorder", "safety", "min ", "max ")):
            score -= 50.0
        if score > best_stock_score and score >= 40.0:
            best_stock_score = score
            stock_idx = p["idx"]
    if stock_idx is not None:
        used.add(stock_idx)

    # 5. Detect OPTIONAL: UNIT PRICE / COST
    price_idx: int | None = None
    best_price_score = 0.0
    for p in profiles:
        if p["idx"] in used or p["num_ratio"] < 0.6:
            continue
        score = 0.0
        if _has_any(p, ("unit price", "unit cost", "selling price", "cost price", "price", "cost", "rate", "mrp", "lkr", "mila", "මිල")):
            score += 65.0
        if _has_any(p, ("total", "revenue", "amount", "subtotal")):
            score -= 25.0
        if _has_any(p, ("discount", "tax", "profit", "margin", "stock", "qty", "quantity", "units", "shelf", "days", "postal", "zip", "id")):
            score -= 55.0
        if score > best_price_score and score >= 40.0:
            best_price_score = score
            price_idx = p["idx"]
    if price_idx is not None:
        used.add(price_idx)

    # 6. Detect OPTIONAL: SUPPLIER
    supplier_idx: int | None = None
    best_sup_score = 0.0
    for p in profiles:
        if p["idx"] in used or not p["is_text"]:
            continue
        score = 0.0
        if _has_any(p, ("supplier", "vendor", "distributor", "manufacturer", "wholesaler", "brand", "company", "සැපයුම්කරු")):
            score += 65.0
        if _has_any(p, ("product", "item", "customer", "city", "country", "state", "address", "email", "phone", "id")):
            score -= 55.0
        if score > best_sup_score and score >= 40.0:
            best_sup_score = score
            supplier_idx = p["idx"]
    if supplier_idx is not None:
        used.add(supplier_idx)

    # 7. Detect OPTIONAL: SHELF LIFE / PERISHABLE
    shelf_idx: int | None = None
    best_shelf_score = 0.0
    for p in profiles:
        if p["idx"] in used or p["date_ratio"] >= 0.5 or not p["non_empty"]:
            continue
        score = 0.0
        if _has_any(p, ("shelf life", "shelf", "perishable", "life days", "expiry days", "expire days", "කල් ඉකුත්")):
            score += 65.0
        if score > best_shelf_score and score >= 40.0:
            best_shelf_score = score
            shelf_idx = p["idx"]

    return {
        "date": best_date_idx,
        "product": best_prod_idx,
        "quantity": best_qty_idx,
        "current_stock": stock_idx,
        "unit_price": price_idx,
        "supplier": supplier_idx,
        "shelf_life": shelf_idx,
    }


def _validate_mapped_dataset(
    raw_df: pd.DataFrame,
    column_map: dict,
    lang: str,
) -> tuple[list[str], list[str]]:
    """Validate mapped dataset before running cleaning/forecasting. Returns (blocking_errors, soft_warnings)."""
    errors: list[str] = []
    warnings: list[str] = []
    is_si = lang == "සිංහල"

    cols = [str(c) for c in raw_df.columns]
    unnamed_ratio = sum(1 for c in cols if c.strip().lower().startswith("unnamed:")) / max(1, len(cols))
    if unnamed_ratio >= 0.5:
        errors.append(
            "**1 වෙනි පේළියේ තීරු නම් (Column Headers) හමු නොවීය:** මෙම Excel file එකේ උඩින් මාතෘකා පේළි හෝ හිස් පේළි තිබෙන බව පෙනේ (`Unnamed:` තීරු වැඩියි). තීරු නම් **1 වෙනි පේළියට (Row 1)** ගෙන නැවත upload කරන්න."
            if is_si
            else "**Column headers are missing on Row 1:** Most columns appear as `Unnamed:`, which usually means there are title banners or blank rows at the top of the sheet. Move the table headers to **Row 1** and re-upload."
        )

    col_date = column_map["date"]
    col_prod = column_map["product"]
    col_qty = column_map["quantity"]

    if len({col_date, col_prod, col_qty}) < 3:
        errors.append(
            f"**අනිවාර්ය තීරු 3 වෙනස් විය යුතුය:** දැනට Date (`{col_date}`), Product (`{col_prod}`), සහ Quantity (`{col_qty}`) සඳහා එකම තීරුවක් තේරී ඇත. **File Upload සහ සැකසුම් → තීරු සකසන්න** වෙතින් වෙනස් තීරු 3ක් තෝරන්න."
            if is_si
            else f"**Date, Product, and Quantity must be 3 different columns:** Currently mapped to Date (`{col_date}`), Product (`{col_prod}`), Quantity (`{col_qty}`). Update them in **Upload & Settings → Column Mapping**."
        )
        return errors, warnings

    # 1. Check Date column
    d_total, d_valid, unique_days = _inspect_date_series(raw_df[col_date])
    date_ratio = d_valid / max(1, d_total)
    if d_total == 0 or d_valid == 0 or date_ratio < 0.2:
        sample_vals = ", ".join(str(v)[:20] for v in raw_df[col_date].dropna().head(3).tolist()) or "Empty"
        errors.append(
            f"**වලංගු දින (Date) හමු නොවීය (`{col_date}` තීරුව):** මෙම file එකේ විකුණුම් දින තීරුවක් හඳුනාගැනීමට නොහැකි විය (උදා: `{sample_vals}`). විකුණුම් දින ඇති file එකක් upload කරන්න."
            if is_si
            else f"**No valid dates found (`{col_date}`):** Could not detect a valid sales date column (sample values: `{sample_vals}`). Demand forecasting requires daily sales history with dates."
        )
    elif unique_days < 2:
        errors.append(
            f"**දත්ත ඇත්තේ එක් දිනක (1 day) පමණි (`{col_date}`):** ඉල්ලුම් අනාවැකි (Forecasting) ගණනය කිරීමට අවම වශයෙන් විවිධ දින කිහිපයක විකුණුම් ඉතිහාසයක් අවශ්‍ය වේ."
            if is_si
            else f"**Only 1 unique date found in `{col_date}`:** Time-series demand forecasting requires sales history across multiple days (ideally 2–4+ weeks)."
        )
    elif unique_days < 14:
        warnings.append(
            f"මෙම file එකේ ඇත්තේ **දින {unique_days}ක** විකුණුම් දත්ත පමණි. වඩාත් නිවැරදි අනාවැකි සඳහා අවම වශයෙන් සති 3–4කවත් දෛනික දත්ත upload කිරීම සුදුසුයි."
            if is_si
            else f"This file only spans **{unique_days} unique days** of sales. Forecasts will still run, but 3–4+ weeks of daily history produces much more accurate projections."
        )

    # 2. Check Product column
    prod_non_empty = int(raw_df[col_prod].dropna().astype(str).str.strip().ne("").sum())
    if prod_non_empty == 0:
        errors.append(
            f"**භාණ්ඩ නම් (Product) හිස්ය (`{col_prod}` තීරුව):** මෙම file එකේ භාණ්ඩ නම් තීරුවක් හමු නොවීය."
            if is_si
            else f"**Product column `{col_prod}` is empty:** No product names were found in this file."
        )

    # 3. Check Quantity column
    q_total, q_num, q_pos = _inspect_quantity_series(raw_df[col_qty])
    qty_ratio = q_num / max(1, q_total)
    if q_total == 0 or q_num == 0 or qty_ratio < 0.2:
        sample_vals = ", ".join(str(v)[:20] for v in raw_df[col_qty].dropna().head(3).tolist()) or "Empty"
        errors.append(
            f"**වලංගු විකුණුම් ප්‍රමාණ (Quantity) හමු නොවීය (`{col_qty}` තීරුව):** සංඛ්‍යාත්මක විකුණුම් ප්‍රමාණ තීරුවක් හඳුනාගැනීමට නොහැකි විය (උදා: `{sample_vals}`)."
            if is_si
            else f"**No valid numeric quantities found (`{col_qty}`):** Could not detect a numeric sales quantity column (sample values: `{sample_vals}`)."
        )
    elif q_pos == 0:
        errors.append(
            f"**ධන විකුණුම් ප්‍රමාණ (Positive Sales) නොමැත (`{col_qty}` තීරුව):** සියලුම අගයන් 0 හෝ ඍණ අගයන් බැවින් ඉල්ලුම අනාවැකි කළ නොහැක."
            if is_si
            else f"**No positive sales quantities found in `{col_qty}`:** All values are zero or negative, so demand cannot be forecasted."
        )

    return errors, warnings


@st.cache_data(show_spinner=False)
def load_cached_file(file_bytes: bytes, file_name: str) -> pd.DataFrame:
    buf = io.BytesIO(file_bytes)
    buf.name = file_name
    return load_sales_file(buf)


@st.cache_data(show_spinner=False)
def run_cached_pipeline(
    raw_df: pd.DataFrame,
    column_map: dict,
    top_n_products: int | None,
    forecast_days: int,
    evaluate_accuracy: bool,
    remove_duplicates: bool = True,
    adjust_stockouts: bool = True,
):
    daily_df, meta_df, audit_report = clean_sales_data(
        raw_df,
        column_map=column_map,
        top_n_products=top_n_products,
        remove_duplicates=remove_duplicates,
        adjust_stockouts=adjust_stockouts,
    )
    forecasts = (
        forecast_all_products(
            daily_df,
            forecast_days=forecast_days,
            evaluate_accuracy=evaluate_accuracy,
            max_workers=2,
        )
        if not daily_df.empty
        else {}
    )
    return daily_df, meta_df, audit_report, forecasts


demo_path = Path(__file__).resolve().parent / "data" / "lanka_shop_messy_sales.xlsx"

if "lang" not in st.session_state:
    st.session_state.lang = "English"
if "active_view" not in st.session_state:
    st.session_state.active_view = "workbench"
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []
if "chat_turns_used" not in st.session_state:
    st.session_state.chat_turns_used = 0
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None
if "uploaded_files_store" not in st.session_state:
    st.session_state.uploaded_files_store = {}
if "seen_upload_sigs" not in st.session_state:
    st.session_state.seen_upload_sigs = set()
if "upload_errors" not in st.session_state:
    st.session_state.upload_errors = []
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0
if "use_demo_toggle" not in st.session_state:
    st.session_state.use_demo_toggle = demo_path.exists()
if st.session_state.pop("force_disable_demo", False):
    st.session_state.use_demo_toggle = False


def _remove_single_file(file_id: str):
    st.session_state.uploaded_files_store.pop(file_id, None)
    st.session_state.seen_upload_sigs.discard(file_id)
    st.session_state.pop(f"sel_file_{file_id}", None)
    st.session_state.upload_errors = []
    st.session_state.uploader_key += 1
    st.session_state.chat_messages = []
    st.session_state.pending_prompt = None


def _reset_all_data():
    for fid in list(st.session_state.uploaded_files_store.keys()):
        st.session_state.pop(f"sel_file_{fid}", None)
    st.session_state.uploaded_files_store = {}
    st.session_state.seen_upload_sigs = set()
    st.session_state.upload_errors = []
    st.session_state.use_demo_toggle = False
    st.session_state.uploader_key += 1
    st.session_state.chat_messages = []
    st.session_state.pending_prompt = None


def _toggle_language():
    st.session_state.lang = "සිංහල" if st.session_state.lang == "English" else "English"


top_brand, top_spacer, top_actions = st.columns([2.2, 0.8, 1.6], vertical_alignment="center")

with top_actions:
    act_c1, act_c2 = st.columns([1.35, 0.75], vertical_alignment="center")
    lang_choice = st.session_state.lang
    t = TEXT[lang_choice]

    with act_c2:
        switch_lbl = "🌐 සිංහල" if lang_choice == "English" else "🌐 English"
        switch_help = "සිංහල භාෂාවට මාරු වන්න" if lang_choice == "English" else "Switch to English"
        st.button(
            switch_lbl,
            key="lang_toggle_btn",
            use_container_width=True,
            help=switch_help,
            on_click=_toggle_language,
        )

    with act_c1:
        with st.popover(t["settings_btn"], use_container_width=True):
            use_demo = st.toggle(t["use_demo"], key="use_demo_toggle")
            uploaded_files = st.file_uploader(
                t["upload_label"],
                type=["xlsx", "xls", "csv"],
                accept_multiple_files=True,
                key=f"sales_uploader_{st.session_state.uploader_key}",
            )

            if st.session_state.uploaded_files_store:
                file_count = len(st.session_state.uploaded_files_store)
                sel_count = sum(
                    1
                    for fid, item in st.session_state.uploaded_files_store.items()
                    if st.session_state.get(f"sel_file_{fid}", item.get("selected", True))
                )
                hdr_txt = (
                    f"Uploaded files ({sel_count}/{file_count} selected)"
                    if lang_choice == "English"
                    else f"උඩුගත කළ files ({sel_count}/{file_count} තෝරා ඇත)"
                )
                st.caption(hdr_txt)

                for fid, f_info in list(st.session_state.uploaded_files_store.items()):
                    fc_chk, fc_name, fc_del = st.columns([0.55, 3.65, 0.85], vertical_alignment="center", gap="small")
                    with fc_chk:
                        is_selected = st.checkbox(
                            f"Select {f_info['name']}",
                            value=f_info.get("selected", True),
                            key=f"sel_file_{fid}",
                            label_visibility="collapsed",
                        )
                        st.session_state.uploaded_files_store[fid]["selected"] = is_selected
                    with fc_name:
                        safe_fname = html.escape(f_info["name"])
                        row_lbl = "rows" if lang_choice == "English" else "පේළි"
                        dim_style = "" if is_selected else ' style="opacity: 0.45;"'
                        st.markdown(
                            f'<div class="uploaded-file-item"{dim_style}>📄 {safe_fname}'
                            f'<div class="uploaded-file-meta">{f_info["rows"]:,} {row_lbl}</div></div>',
                            unsafe_allow_html=True,
                        )
                    with fc_del:
                        st.button(
                            "✕",
                            key=f"del_file_{fid}",
                            help=t["delete_file_help"],
                            use_container_width=True,
                            on_click=_remove_single_file,
                            args=(fid,),
                        )

                st.button(
                    t["clear_uploaded"],
                    use_container_width=True,
                    on_click=_reset_all_data,
                    key="popover_clear_btn",
                )

            tmpl_btn_lbl = (
                "⬇ Download Excel Template (.xlsx)"
                if lang_choice == "English"
                else "⬇ Excel ආකෘතිය බාගන්න (.xlsx)"
            )
            tmpl_help = (
                "Includes ready-made Date, Product, Quantity, Stock, Price, and Supplier headers."
                if lang_choice == "English"
                else "Date, Product, Quantity, Stock, Price, සහ Supplier යන තීරු සකසා ඇති හිස් Excel file එකක් ලැබේ."
            )
            tmpl_caption = (
                "💡 Don't have a sales sheet yet? Download this template to see the required columns or enter your shop's sales data and upload it above."
                if lang_choice == "English"
                else "💡 ඔබ ළඟ විකුණුම් Excel file එකක් නැත්නම්, නිවැරදි තීරු (Columns) බලාගෙන දත්ත ඇතුළත් කර upload කිරීමට මෙය බාගන්න."
            )
            st.download_button(
                label=tmpl_btn_lbl,
                data=create_blank_template(),
                file_name="shop_sales_template.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                help=tmpl_help,
            )
            st.caption(tmpl_caption)
            st.divider()
            is_en = lang_choice == "English"

            with st.expander(
                "📖 Settings Guide (What do these do?)"
                if is_en
                else "📖 සැකසුම් විස්තරය (මේවායින් වෙන්නේ මොකක්ද?)",
                expanded=False,
            ):
                if is_en:
                    st.markdown(
                        """
- **Products to Analyze:** Number of top-selling items to forecast (fewer items = faster loading).
- **Forecast Horizon (Days):** How many upcoming days to plan orders for (30, 60, or 90 days).
- **Safety Stock (%):** Extra buffer added on top of predicted demand to prevent sudden stockouts.
- **Lead Time (Days):** Days your supplier takes to deliver after placing an order.
- **Pack / Case Size:** Rounds order quantities up to whole boxes/dozens (keep `1` for single units).
- **Profit Margin (%):** Converts selling prices in your sheet to wholesale cost for accurate order budgets (`0` uses file prices directly).
- **Perishable Cap (Days):** Limits short shelf-life items (milk, bread, yoghurt, eggs) to a few days of stock to stop spoilage.
- **Remove Duplicates:** Deletes accidental duplicate bill rows from POS/Excel exports.
- **Adjust Stockout Days:** Fixes zero-sale days caused by running out of stock so demand isn't underestimated.
- **Show Accuracy (WAPE):** Tests forecast error % on past data (takes a few extra seconds).
- **Column Mapping (Auto):** Auto-detects your spreadsheet columns; open only if a column looks wrong.
                        """
                    )
                else:
                    st.markdown(
                        """
- **විශ්ලේෂණය කරන භාණ්ඩ ගණන:** වැඩිපුරම විකිණෙන භාණ්ඩ කීයක් විශ්ලේෂණය කරන්නද (අඩු ගාණක් තේරුවොත් වේගවත්).
- **අනාවැකි කාලසීමාව (දින):** ඉදිරි දින කීයකට (30, 60, 90) තොග සැලසුම් කරන්නද.
- **ආරක්ෂිත තොගය (%):** හදිසියේ ඉල්ලුම වැඩි වුණොත් බඩු ඉවර නොවී තියාගන්න අමතර තොග ප්‍රතිශතය.
- **බඩු ලැබීමට ගතවන දින (Lead Time):** Supplier ට ඇණවුම දාලා බඩු කඩේට එන්න යන දවස් ගණන.
- **ඇණවුම් පැකට් / පෙට්ටි ප්‍රමාණය:** දුසිම්/පෙට්ටි ගණනින් ගන්න බඩු වටයා ගන්න (තනිව ගන්නවා නම් `1` තියන්න).
- **ලාභ ආන්තිකය (%):** File එකේ තියෙන්නේ විකුණන මිල නම්, ලාභය අඩු කරලා ඇත්ත තොග වියදම හදාගන්න (`0` නම් file මිලම ගන්නවා).
- **නරක් වන භාණ්ඩ සීමාව (දින):** කිරි, පාන්, යෝගට්, බිත්තර වගේ බඩු නරක් නොවෙන්න උපරිම දවස් ගණනකට සීමා කරනවා.
- **අනුපිටපත් (Duplicates) ඉවත් කරන්න:** වැරදිලා දෙපාරක් වැටුණු බිල් පේළි ඉබේම අයින් කරනවා.
- **තොග අවසන් වූ දින නිවැරදි කරන්න:** බඩු ඉවර වෙලා විකුණුම් `0` වුණු දවස් නිසා අනාවැකිය අඩු වෙන එක හදනවා.
- **නිරවද්‍යතාවය (WAPE):** පරණ දත්ත වලින් අනාවැකි දෝෂ ප්‍රතිශතය (`Err %`) බලන්න (තත්පර කිහිපයක් වැඩිපුර ගන්නවා).
- **තීරු ගැලපීම (ස්වයංක්‍රීයයි):** File එකේ තීරු ඉබේම හඳුනාගන්නවා — වැරදි නම් විතරක් අතින් වෙනස් කරන්න.
                        """
                    )

            top_n_choice = st.selectbox(
                t["top_n_label"],
                [15, 20, 30, 50, 100, "All"],
                index=1,
                help=(
                    "How many top-selling products to forecast. Fewer items load faster."
                    if is_en
                    else "වැඩිපුරම විකිණෙන භාණ්ඩ කීයක් විශ්ලේෂණය කරන්නද (අඩු ගාණක් වේගවත්)."
                ),
            )
            if top_n_choice == "All":
                st.caption(f"⚠️ {t['top_n_all_warn']}")
            top_n_products = None if isinstance(top_n_choice, str) else int(top_n_choice)
            forecast_days = st.select_slider(
                t["forecast_days"],
                options=[30, 60, 90],
                value=30,
                help=(
                    "Number of upcoming days to forecast demand and plan reorders."
                    if is_en
                    else "ඉදිරි දින කීයකට විකුණුම් අනාවැකි සහ ඇණවුම් සැලසුම් කරන්නද."
                ),
            )
            safety_stock_pct = st.slider(
                t["safety_stock"],
                min_value=0,
                max_value=40,
                value=15,
                step=5,
                help=(
                    "Extra buffer % added above predicted sales to prevent unexpected stockouts."
                    if is_en
                    else "හදිසියේ ඉල්ලුම වැඩි වුණොත් බඩු ඉවර නොවී තියාගන්න අමතර තොග ප්‍රතිශතය."
                ),
            )
            lead_time_days = st.slider(
                t["lead_time"],
                min_value=0,
                max_value=14,
                value=3,
                step=1,
                help=(
                    "Days taken by your supplier to deliver stock after placing an order."
                    if is_en
                    else "Supplier ට ඇණවුම දාලා බඩු කඩේට ලැබෙන්න ගතවෙන දවස් ගණන."
                ),
            )
            pack_size = st.selectbox(
                t["pack_size"],
                [1, 5, 10, 12, 24],
                index=0,
                help=(
                    "Rounds order quantities up to whole packs/boxes. Keep 1 for individual units."
                    if is_en
                    else "පෙට්ටි/දුසිම් ගණනින් ඇණවුම් කරනවා නම් ප්‍රමාණය තෝරන්න (තනිව ගන්නවා නම් 1)."
                ),
            )
            profit_margin_pct = st.slider(
                t["profit_margin"], min_value=0, max_value=50, value=0, step=5, help=t["profit_margin_help"]
            )
            perishable_max_days = st.selectbox(
                t["perishable_cap"],
                options=[0, 3, 5, 7, 10, 14],
                index=3,
                format_func=lambda x: (
                    ("Off" if is_en else "අක්‍රීයයි")
                    if x == 0
                    else (f"{x} days" if is_en else f"දින {x}")
                ),
                help=t["perishable_cap_help"],
            )
            remove_duplicates = st.toggle(t["remove_dups"], value=True, help=t["remove_dups_help"])
            adjust_stockouts = st.toggle(t["adjust_stockouts"], value=True, help=t["adjust_stockouts_help"])
            evaluate_accuracy = st.toggle(
                t["eval_acc"],
                value=False,
                help=(
                    "Backtests forecast accuracy (WAPE Error %) on past data. Takes a few extra seconds."
                    if is_en
                    else "පරණ දත්ත වලින් අනාවැකි දෝෂ ප්‍රතිශතය (Err %) පරීක්ෂා කරයි (තත්පර කිහිපයක් වැඩිපුර යයි)."
                ),
            )

            col_map_placeholder = st.container()

if uploaded_files:
    new_in_batch = [
        uf for uf in uploaded_files
        if f"{uf.name}:{uf.size}" not in st.session_state.seen_upload_sigs
    ]
    if new_in_batch:
        st.session_state.upload_errors = []
        added_any = False
        failed_any = False
        for uf in new_in_batch:
            fid = f"{uf.name}:{uf.size}"
            st.session_state.seen_upload_sigs.add(fid)
            try:
                new_df = load_cached_file(uf.getvalue(), uf.name)
                if new_df is None or new_df.empty:
                    st.session_state.upload_errors.append(
                        {"name": uf.name, "err": "EmptyDataError: No rows found"}
                    )
                    failed_any = True
                    continue
                st.session_state.uploaded_files_store[fid] = {
                    "name": uf.name,
                    "rows": len(new_df),
                    "df": new_df,
                    "selected": True,
                }
                added_any = True
            except Exception as e:
                st.session_state.upload_errors.append({"name": uf.name, "err": str(e)})
                failed_any = True

        if added_any:
            st.session_state.force_disable_demo = True
            st.session_state.chat_messages = []
            st.session_state.pending_prompt = None
            st.rerun()
        elif failed_any:
            st.session_state.uploader_key += 1
            st.rerun()

selected_items = [
    item
    for item in st.session_state.uploaded_files_store.values()
    if item.get("selected", True)
]

raw_df = None
schema_mismatch = False
if use_demo and demo_path.exists():
    raw_df = load_cached_file(demo_path.read_bytes(), demo_path.name)
elif selected_items:
    if len(selected_items) == 1:
        raw_df = selected_items[0]["df"]
    else:
        col_sets = [
            {str(c).strip().lower() for c in item["df"].columns}
            for item in selected_items
        ]
        common_cols = set.intersection(*col_sets)
        if len(common_cols) < 3:
            schema_mismatch = True
        else:
            raw_df = pd.concat([item["df"] for item in selected_items], ignore_index=True)

with top_brand:
    st.markdown(
        f'<div class="brand-lockup">'
        f'<div class="brand-logo">{LOGO_SVG}</div>'
        f'<div class="brand-text-wrap">'
        f'<div class="brand-title-line"><span class="brand-name">{APP_NAME}</span></div>'
        f'<div class="brand-subtitle">{t["brand_topic"]}</div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

st.markdown('<div class="top-divider"></div>', unsafe_allow_html=True)

n1, n2, n3, n4, n_spacer, n_reset = st.columns([1.15, 1.15, 1.0, 1.1, 0.65, 0.95])
with n1:
    if st.button(
        t["nav_workbench"],
        type="primary" if st.session_state.active_view == "workbench" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_view = "workbench"
        st.rerun()
with n2:
    if st.button(
        t["nav_analytics"],
        type="primary" if st.session_state.active_view == "analytics" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_view = "analytics"
        st.rerun()
with n3:
    if st.button(
        t["nav_audit"],
        type="primary" if st.session_state.active_view == "audit" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_view = "audit"
        st.rerun()
with n4:
    if st.button(
        t["nav_assistant"],
        type="primary" if st.session_state.active_view == "assistant" else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_view = "assistant"
        st.rerun()
with n_reset:
    if raw_df is not None or st.session_state.uploaded_files_store or st.session_state.upload_errors:
        st.button(
            t["reset_data_btn"],
            use_container_width=True,
            on_click=_reset_all_data,
            key="nav_clear_data_btn",
        )

if st.session_state.upload_errors:
    err_lines = [
        "• " + _diagnose_file_read_error(item["name"], item["err"], lang_choice)
        for item in st.session_state.upload_errors
    ]
    err_hdr = (
        "**සමහර Files කියවීමට නොහැකි විය:**"
        if lang_choice == "සිංහල"
        else "**Unable to read uploaded file(s):**"
    )
    err_tip = (
        "\n\n*ඉඟිය: නිවැරදි format එක බලාගැනීමට **File Upload සහ සැකසුම් → Blank Excel Template** download කර බලන්න.*"
        if lang_choice == "සිංහල"
        else "\n\n*Tip: Download the **Blank Excel Template** inside **Upload & Settings** to see the exact expected structure.*"
    )
    st.error(err_hdr + "\n\n" + "\n".join(err_lines) + err_tip)

if schema_mismatch:
    file_names_str = ", ".join(f"`{item['name']}`" for item in selected_items)
    if lang_choice == "English":
        st.warning(
            f"**Column mismatch across selected files:** {file_names_str} have different column formats and cannot be combined into one analysis.\n\n"
            "• To analyze different datasets separately, open **Upload & Settings** and tick **only one file** at a time.\n"
            "• Multi-file selection is designed for combining files with matching columns (e.g., Jan + Feb POS exports from the same shop)."
        )
    else:
        st.warning(
            f"**තෝරාගත් files වල තීරු (Columns) නොගැලපේ:** {file_names_str} වල තීරු නම් එකිනෙකට වෙනස් නිසා ඒවා එකට එකතු කර විශ්ලේෂණය කළ නොහැක.\n\n"
            "• වෙනස් datasets බැලීමට **File Upload සහ සැකසුම්** විවෘත කර වරකට **එක් file එකක් පමණක්** tick (✓) කරන්න.\n"
            "• Files කිහිපයක් එකවර තේරීම සුදුසු වන්නේ එකම කඩේ සමාන තීරු සහිත මාසික files (උදා: ජනවාරි + පෙබරවාරි) එකතු කිරීමටයි."
        )
    st.stop()

if raw_df is None:
    if st.session_state.uploaded_files_store:
        msg = (
            "Tick at least one file inside 'Upload & Settings' to start analyzing."
            if lang_choice == "English"
            else "විශ්ලේෂණය ආරම්භ කිරීමට 'File Upload සහ සැකසුම්' තුළින් අවම වශයෙන් එක් file එකක්වත් තෝරන්න (✓)."
        )
        st.info(msg)
    elif not st.session_state.upload_errors:
        st.info(t["no_data_info"])
    st.stop()

if raw_df.empty or len(raw_df.columns) < 3:
    found_cols = ", ".join(f"`{c}`" for c in raw_df.columns) if len(raw_df.columns) > 0 else "None"
    if lang_choice == "සිංහල":
        st.error(
            f"**මෙම file එක StockPulse විශ්ලේෂණය සඳහා නොගැලපේ (තීරු {len(raw_df.columns)}ක් පමණයි හමුවුණේ):**\n\n"
            f"• අවම වශයෙන් **තීරු 3ක්** අවශ්‍ය වේ: **Date (දිනය)**, **Product (භාණ්ඩය)**, සහ **Quantity (විකුණුණු ගණන)**.\n"
            f"• දැනට හමුවූ තීරු: {found_cols}\n\n"
            "• නිවැරදි ආකෘතිය සඳහා **File Upload සහ සැකසුම් → Blank Excel Template** download කර බලන්න."
        )
    else:
        st.error(
            f"**This dataset is not compatible with StockPulse (only {len(raw_df.columns)} column(s) found):**\n\n"
            "• At least **3 required columns** are needed: **Date**, **Product**, and **Quantity Sold**.\n"
            f"• Detected columns: {found_cols}\n\n"
            "• Download the **Blank Excel Template** inside **Upload & Settings** to see the required format."
        )
    if not raw_df.empty:
        with st.expander("Preview of uploaded file (first 5 rows)" if lang_choice == "English" else "උඩුගත කළ file එකේ පළමු පේළි 5"):
            st.dataframe(raw_df.head(5), use_container_width=True)
    st.stop()

cols = list(raw_df.columns)
auto_idx = _auto_detect_columns(raw_df)
cols_sig = hashlib.md5("|".join(str(c) for c in cols).encode("utf-8")).hexdigest()[:8]

with col_map_placeholder:
    expander_lbl = (
        f"{t['col_map_header']} (Auto)"
        if lang_choice == "English"
        else f"{t['col_map_header']} (ස්වයංක්‍රීයයි)"
    )
    with st.expander(expander_lbl, expanded=False):
        st.caption(
            "Automatically detected from your file. Only change these if a column looks wrong."
            if lang_choice == "English"
            else "ඔබේ file එකේ දත්ත අනුව ස්වයංක්‍රීයව හඳුනාගෙන ඇත. යම් තීරුවක් වැරදි නම් පමණක් වෙනස් කරන්න."
        )
        col_date = st.selectbox(
            t["col_date"], cols, index=auto_idx["date"], key=f"map_date_{cols_sig}_{lang_choice}"
        )
        col_prod = st.selectbox(
            t["col_prod"], cols, index=auto_idx["product"], key=f"map_prod_{cols_sig}_{lang_choice}"
        )
        col_qty = st.selectbox(
            t["col_qty"], cols, index=auto_idx["quantity"], key=f"map_qty_{cols_sig}_{lang_choice}"
        )
        stock_options = [t["opt_none_forecast"]] + cols
        col_stock = st.selectbox(
            t["col_stock"],
            stock_options,
            index=0 if auto_idx["current_stock"] is None else auto_idx["current_stock"] + 1,
            key=f"map_stock_{cols_sig}_{lang_choice}",
        )
        price_options = [t["opt_none"]] + cols
        col_price = st.selectbox(
            t["col_price"],
            price_options,
            index=0 if auto_idx["unit_price"] is None else auto_idx["unit_price"] + 1,
            key=f"map_price_{cols_sig}_{lang_choice}",
        )
        sup_options = [t["opt_none"]] + cols
        col_supplier = st.selectbox(
            t["col_supplier"],
            sup_options,
            index=0 if auto_idx["supplier"] is None else auto_idx["supplier"] + 1,
            key=f"map_sup_{cols_sig}_{lang_choice}",
        )
        shelf_options = [t["opt_none"]] + cols
        col_shelf = st.selectbox(
            t["col_shelf_life"],
            shelf_options,
            index=0 if auto_idx["shelf_life"] is None else auto_idx["shelf_life"] + 1,
            key=f"map_shelf_{cols_sig}_{lang_choice}",
        )

    column_map = {
        "date": col_date,
        "product": col_prod,
        "quantity": col_qty,
        "current_stock": None if col_stock == t["opt_none_forecast"] else col_stock,
        "unit_price": None if col_price == t["opt_none"] else col_price,
        "supplier": None if col_supplier == t["opt_none"] else col_supplier,
        "shelf_life": None if col_shelf == t["opt_none"] else col_shelf,
    }

val_errors, val_warnings = _validate_mapped_dataset(raw_df, column_map, lang_choice)
if val_errors:
    hdr = (
        "**මෙම Dataset එක විශ්ලේෂණය කළ නොහැක — පහත ගැටලු හමු විය:**"
        if lang_choice == "සිංහල"
        else "**Cannot analyze this dataset — please review the issue(s) below:**"
    )
    fix_hint = (
        "\n\n*හදාගන්න විදිහ: ඔබේ file එකේ තීරු නම් අසාමාන්‍ය නම් **File Upload සහ සැකසුම් → තීරු සකසන්න (ස්වයංක්‍රීයයි)** වලින් නිවැරදි තීරු තෝරන්න. නැතහොත් **Blank Excel Template** එක භාවිතා කරන්න.*"
        if lang_choice == "සිංහල"
        else "\n\n*How to fix: If your file uses unusual column names, open **Upload & Settings → Column Mapping (Auto)** to override them — or use the **Blank Excel Template**.*"
    )
    st.error(hdr + "\n\n" + "\n".join(f"• {e}" for e in val_errors) + fix_hint)
    with st.expander("Preview of uploaded file (first 5 rows)" if lang_choice == "English" else "උඩුගත කළ file එකේ පළමු පේළි 5"):
        st.dataframe(raw_df.head(5), use_container_width=True)
    st.stop()

for warn_msg in val_warnings:
    st.warning(warn_msg)

try:
    spinner_msg = "Updating demand projections..." if lang_choice == "English" else "ඉල්ලුම් අනාවැකි යාවත්කාලීන වෙමින්..."
    with st.spinner(spinner_msg):
        daily_df, meta_df, audit_report, forecasts = run_cached_pipeline(
            raw_df,
            column_map,
            top_n_products,
            forecast_days,
            evaluate_accuracy,
            remove_duplicates,
            adjust_stockouts,
        )
    has_stock = audit_report["has_stock_data"]
    has_supplier = audit_report["has_supplier_data"]
    rec_df = generate_recommendations(
        meta_df,
        forecasts,
        safety_stock_pct=safety_stock_pct,
        forecast_days=forecast_days,
        has_stock_data=has_stock,
        lead_time_days=lead_time_days,
        pack_size=pack_size,
        profit_margin_pct=profit_margin_pct,
        perishable_max_days=perishable_max_days,
    )
except Exception as e:
    if lang_choice == "සිංහල":
        st.error(
            "**දත්ත සැකසීමේදී ගැටලුවක් ඇතිවිය:** මෙම file එකේ දත්ත ආකෘතිය StockPulse හා නොගැලපේ.\n\n"
            "• **File Upload සහ සැකසුම් → තීරු සකසන්න (ස්වයංක්‍රීයයි)** වල Date, Product, සහ Quantity තීරු නිවැරදිව හඳුනාගෙන ඇත්දැයි පරීක්ෂා කරන්න."
        )
    else:
        st.error(
            "**Unable to process this dataset:** The data format could not be parsed cleanly.\n\n"
            "• Check **Upload & Settings → Column Mapping (Auto)** to verify Date, Product, and Quantity were detected correctly."
        )
    with st.expander("Technical error details" if lang_choice == "English" else "තාක්ෂණික දෝෂ විස්තර"):
        st.code(str(e))
    st.stop()

if rec_df.empty:
    orig_r = audit_report.get("original_rows", len(raw_df))
    inv_d = audit_report.get("invalid_dates_removed", 0)
    inv_q = audit_report.get("invalid_qty_removed", 0)
    if lang_choice == "සිංහල":
        st.warning(
            f"**වලංගු විකුණුම් දත්ත ඉතිරි නොවීය:** මුළු පේළි {orig_r:,}න් වලංගු නොවන දින පේළි **{inv_d:,}** ක් සහ වලංගු නොවන ප්‍රමාණ පේළි **{inv_q:,}** ක් ඉවත් වූ පසු විශ්ලේෂණය කිරීමට දත්ත ඉතිරි නොවීය.\n\n"
            "• කරුණාකර **File Upload සහ සැකසුම් → තීරු සකසන්න (ස්වයංක්‍රීයයි)** පරීක්ෂා කරන්න."
        )
    else:
        st.warning(
            f"**No valid sales rows remained after cleaning:** Out of {orig_r:,} rows, **{inv_d:,}** had invalid dates and **{inv_q:,}** had invalid quantities.\n\n"
            "• Please check **Upload & Settings → Column Mapping (Auto)** and verify your file contains valid sales records."
        )
    with st.expander("Preview of uploaded file (first 5 rows)" if lang_choice == "English" else "උඩුගත කළ file එකේ පළමු පේළි 5"):
        st.dataframe(raw_df.head(5), use_container_width=True)
    st.stop()

action_col = "action_en" if lang_choice == "English" else "action_si"
reason_col = "reason_en" if lang_choice == "English" else "reason_si"
today_str = pd.Timestamp.now().strftime("%Y-%m-%d")

urgent_count = int((rec_df["status_code"] == "URGENT_ORDER").sum())
overstock_count = int((rec_df["status_code"] == "OVERSTOCK").sum())
total_order_units = int(rec_df["order_qty"].sum())
total_order_budget = float(rec_df["est_order_cost_lkr"].sum())

urgent_note = f'<span class="badge-red">{t["badge_urgent"]}</span>' if (has_stock and urgent_count > 0) else f'<span class="ledger-hint">{t["badge_clear"]}</span>'
over_note = f'<span class="badge-amber">{t["badge_over"]}</span>' if (has_stock and overstock_count > 0) else f'<span class="ledger-hint">{t["badge_balanced"]}</span>'
plan_note = t["badge_plan"].format(d=forecast_days)
budget_hint = t["badge_lkr_wholesale"] if profit_margin_pct > 0 else t["badge_lkr"]

st.markdown(
    f'<div class="ledger-bar">'
    f'<div class="ledger-cell"><div class="ledger-head"><span class="ledger-label">{t["kpi_urgent"]}</span>{ICON_ALERT}</div>'
    f'<div class="ledger-main"><span class="ledger-val">{urgent_count if has_stock else "—"}</span>{urgent_note}</div></div>'
    f'<div class="ledger-cell"><div class="ledger-head"><span class="ledger-label">{t["kpi_units"]}</span>{ICON_BOX}</div>'
    f'<div class="ledger-main"><span class="ledger-val">{total_order_units:,}</span><span class="badge-teal">{plan_note}</span></div></div>'
    f'<div class="ledger-cell"><div class="ledger-head"><span class="ledger-label">{t["kpi_budget"]}</span>{ICON_WALLET}</div>'
    f'<div class="ledger-main"><span class="ledger-val">{f"{total_order_budget:,.0f}" if total_order_budget > 0 else "—"}</span><span class="ledger-hint">{budget_hint}</span></div></div>'
    f'<div class="ledger-cell"><div class="ledger-head"><span class="ledger-label">{t["kpi_overstock"]}</span>{ICON_TREND_DOWN}</div>'
    f'<div class="ledger-main"><span class="ledger-val">{overstock_count if has_stock else "—"}</span>{over_note}</div></div>'
    f'</div>',
    unsafe_allow_html=True,
)

if st.session_state.active_view == "workbench":
    left_pane, right_pane = st.columns([1.35, 1.0], gap="medium")

    with left_pane:
        with st.container(border=True):
            selected_supplier = None
            if has_supplier:
                suppliers = sorted(rec_df["supplier"].dropna().unique().tolist())
                if len(suppliers) > 1:
                    sup_choice = st.selectbox(
                        "supplier_filter",
                        options=[t["supplier_filter_all"]] + suppliers,
                        label_visibility="collapsed",
                    )
                    if sup_choice != t["supplier_filter_all"]:
                        selected_supplier = sup_choice

            scoped_rec_df = (
                rec_df[rec_df["supplier"] == selected_supplier].copy()
                if selected_supplier
                else rec_df.copy()
            )

            h_l, h_r = st.columns([1.5, 0.9], vertical_alignment="center")
            with h_l:
                st.markdown(
                    f'<div class="pane-title">{t["list_title"]}</div>'
                    f'<div class="pane-sub">{t["list_hint"]}</div>',
                    unsafe_allow_html=True,
                )

            po_cols = ["product", "current_stock", "predicted_sales", "order_qty", "unit_cost", "est_order_cost_lkr", action_col, reason_col]
            if has_supplier:
                po_cols.insert(1, "supplier")
            po_df = scoped_rec_df[scoped_rec_df["order_qty"] > 0][po_cols].copy()

            with h_r:
                if not po_df.empty:
                    po_clean = prepare_export_df(po_df, lang_choice, forecast_days)
                    sup_tag = f" — {selected_supplier}" if selected_supplier else ""
                    po_title = (
                        f"Purchase Order Plan ({forecast_days} Days){sup_tag}"
                        if lang_choice == "English"
                        else f"භාණ්ඩ ඇණවුම් සැලසුම (දින {forecast_days}){sup_tag}"
                    )
                    po_summary = (
                        f"Generated: {today_str} &nbsp;|&nbsp; Items: {len(po_df)} &nbsp;|&nbsp; "
                        f"Total Units: {int(po_df['order_qty'].sum()):,} &nbsp;|&nbsp; Est. Total: LKR {float(po_df['est_order_cost_lkr'].sum()):,.0f}"
                        if lang_choice == "English"
                        else f"දිනය: {today_str} &nbsp;|&nbsp; භාණ්ඩ: {len(po_df)} &nbsp;|&nbsp; "
                        f"මුළු ඒකක: {int(po_df['order_qty'].sum()):,} &nbsp;|&nbsp; ඇස්තමේන්තු වියදම: රු. {float(po_df['est_order_cost_lkr'].sum()):,.0f}"
                    )
                    safe_sup_slug = re.sub(r"[^A-Za-z0-9]+", "_", selected_supplier).strip("_") if selected_supplier else ""
                    file_prefix = f"StockPulse_PO_{safe_sup_slug}_{forecast_days}d" if safe_sup_slug else f"StockPulse_PO_{forecast_days}days"
                    render_export_popover(
                        po_clean,
                        po_title,
                        po_summary,
                        file_prefix,
                        "Purchase_Order",
                        t["export_btn"],
                        lang_choice,
                        "po",
                    )

            if audit_report["total_unique_products"] > audit_report["unique_products"]:
                st.caption(
                    t["partial_catalog_note"].format(
                        shown=audit_report["unique_products"],
                        total=audit_report["total_unique_products"],
                    )
                )

            st.markdown('<div style="height: 8px;"></div>', unsafe_allow_html=True)

            fc1, fc2 = st.columns([1.05, 1.45])
            with fc1:
                search_q = st.text_input("search", placeholder=t["search_placeholder"], label_visibility="collapsed")
            with fc2:
                status_labels = t["status_labels"]
                avail_st = scoped_rec_df["status_code"].unique().tolist()
                sel_st = st.multiselect(
                    "status",
                    options=avail_st,
                    default=avail_st,
                    format_func=lambda x: status_labels.get(x, x),
                    label_visibility="collapsed",
                )

            filt_df = scoped_rec_df[scoped_rec_df["status_code"].isin(sel_st)].copy()
            if search_q.strip():
                filt_df = filt_df[filt_df["product"].str.contains(search_q.strip(), case=False, na=False)]

            filt_df[action_col] = filt_df[action_col].apply(strip_leading_emoji)
            filt_df = filt_df.reset_index(drop=True)

            disp_cols = ["product", action_col, "predicted_sales", "order_qty"]
            if has_stock:
                disp_cols.insert(2, "current_stock")
                disp_cols.append("days_of_stock_left")
            if evaluate_accuracy:
                disp_cols.append("wape_pct")

            event = st.dataframe(
                filt_df[disp_cols],
                use_container_width=True,
                hide_index=True,
                height=430,
                on_select="rerun",
                selection_mode="single-row",
                column_config={
                    "product": st.column_config.TextColumn("Product" if lang_choice == "English" else "භාණ්ඩය", width="medium"),
                    action_col: st.column_config.TextColumn("Action" if lang_choice == "English" else "පියවර", width="medium"),
                    "current_stock": st.column_config.NumberColumn("Stock" if lang_choice == "English" else "තොගය", format="%d", width="small"),
                    "predicted_sales": st.column_config.NumberColumn(f"{forecast_days}d", format="%d", width="small"),
                    "order_qty": st.column_config.NumberColumn("Order" if lang_choice == "English" else "ඇණවුම", format="%d", width="small"),
                    "days_of_stock_left": st.column_config.ProgressColumn("Cover" if lang_choice == "English" else "දින", format="%.0f d", min_value=0, max_value=60, width="small"),
                    "wape_pct": st.column_config.NumberColumn("Err %", format="%.1f%%", width="small"),
                },
            )

            with st.expander(t["wa_po_title"], expanded=False):
                st.code(
                    format_whatsapp_po(po_df, lang_choice, forecast_days, supplier_name=selected_supplier),
                    language="markdown",
                )

    selected_rows = event.selection.rows if hasattr(event, "selection") else []
    if not filt_df.empty:
        sel_idx = selected_rows[0] if selected_rows and selected_rows[0] < len(filt_df) else 0
        selected_prod = filt_df.iloc[sel_idx]["product"]
    else:
        selected_prod = rec_df.iloc[0]["product"]

    with right_pane:
        with st.container(border=True):
            st.markdown(f'<div class="pane-title" style="margin-bottom:0.65rem;">{t["insp_title"]}</div>', unsafe_allow_html=True)

            prod_row = rec_df[rec_df["product"] == selected_prod].iloc[0]
            fc_res = forecasts[selected_prod]

            banner_cls = "inspector-banner"
            if prod_row["status_code"] == "URGENT_ORDER":
                banner_cls += " inspector-banner-urgent"
            elif prod_row["status_code"] == "OVERSTOCK":
                banner_cls += " inspector-banner-warn"

            st.markdown(
                f'<div class="{banner_cls}">'
                f'<div class="insp-prod">{selected_prod}</div>'
                f'<div class="insp-action">{strip_leading_emoji(prod_row[action_col])}</div>'
                f'<div class="insp-reason">{prod_row[reason_col]}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            demand_shift = st.slider(t["sim_slider"], min_value=-30, max_value=50, value=0, step=5)

            curr_stk_val = int(prod_row["current_stock"]) if pd.notna(prod_row["current_stock"]) else 0
            eff_days = int(prod_row["effective_horizon_days"])
            sim_pred = int(round(prod_row["predicted_sales"] * (1 + demand_shift / 100.0)))
            daily_sim_rate = (prod_row["predicted_sales"] / max(1, forecast_days)) * (1 + demand_shift / 100.0)
            sim_eff_demand = daily_sim_rate * eff_days
            sim_lead = daily_sim_rate * max(0, lead_time_days)
            sim_safety = sim_eff_demand * (safety_stock_pct / 100.0)
            raw_sim_order = max(0, math.ceil((sim_eff_demand + sim_lead + sim_safety) - curr_stk_val)) if has_stock else max(0, math.ceil(sim_eff_demand + sim_lead + sim_safety))
            sim_order = int(math.ceil(raw_sim_order / pack_size) * pack_size) if (raw_sim_order > 0 and pack_size > 1) else raw_sim_order
            sim_cost = sim_order * float(prod_row["unit_cost"])

            order_diff = sim_order - int(prod_row["order_qty"])
            diff_txt = t["delta_vs_base"].format(d=order_diff) if demand_shift != 0 else t["delta_trend"].format(t=prod_row["trend_change_pct"])
            adj_txt = t["delta_adj"].format(s=demand_shift)

            st.markdown(
                f'<div class="mini-stats">'
                f'<div class="mini-box"><div class="mini-lbl">{t["mini_demand"].format(d=forecast_days)}</div><div class="mini-val">{sim_pred:,}</div><div class="mini-delta">{adj_txt}</div></div>'
                f'<div class="mini-box"><div class="mini-lbl">{t["mini_order"]}</div><div class="mini-val">{sim_order:,}</div><div class="mini-delta">{diff_txt}</div></div>'
                f'<div class="mini-box"><div class="mini-lbl">{t["mini_cost"]}</div><div class="mini-val">{f"{sim_cost:,.0f}" if sim_cost > 0 else "—"}</div><div class="mini-delta">LKR</div></div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            st.plotly_chart(
                build_forecast_chart(selected_prod, fc_res, lang_choice, demand_shift_pct=demand_shift),
                use_container_width=True,
                config={"displayModeBar": False},
            )

elif st.session_state.active_view == "analytics":
    c1, c2 = st.columns([1.35, 1], gap="medium")
    with c1:
        with st.container(border=True):
            chart_title = (
                ("Stock vs. Projected Demand" if has_stock else f"Projected Demand ({forecast_days}d)")
                if lang_choice == "English"
                else ("දැනට තොගය සහ අපේක්ෂිත ඉල්ලුම" if has_stock else f"දින {forecast_days} අපේක්ෂිත ඉල්ලුම")
            )
            st.markdown(f'<div class="pane-title" style="margin-bottom:0.4rem;">{chart_title}</div>', unsafe_allow_html=True)
            st.plotly_chart(
                build_stock_vs_demand_chart(rec_df, forecast_days, lang_choice, has_stock),
                use_container_width=True,
                config={"displayModeBar": False},
            )
    with c2:
        with st.container(border=True):
            donut_title = "Order Budget Share" if lang_choice == "English" else "ඇණවුම් වියදම් බෙදීම"
            st.markdown(f'<div class="pane-title" style="margin-bottom:0.4rem;">{donut_title}</div>', unsafe_allow_html=True)
            st.plotly_chart(
                build_budget_donut_chart(rec_df, lang_choice),
                use_container_width=True,
                config={"displayModeBar": False},
            )

    with st.container(border=True):
        bd_cols = ["product", action_col, "current_stock", "predicted_sales", "order_qty", "est_order_cost_lkr", reason_col]
        if has_supplier:
            bd_cols.insert(1, "supplier")
        full_df = rec_df[bd_cols].copy()
        full_df[action_col] = full_df[action_col].apply(strip_leading_emoji)

        b_l, b_r = st.columns([4.2, 0.9], vertical_alignment="center")
        with b_l:
            st.markdown(f'<div class="pane-title">{t["breakdown_title"]}</div>', unsafe_allow_html=True)
        with b_r:
            bd_clean = prepare_export_df(full_df, lang_choice, forecast_days)
            bd_summary = (
                f"Generated: {today_str} &nbsp;|&nbsp; Products: {len(full_df)} &nbsp;|&nbsp; Est. Budget: LKR {total_order_budget:,.0f}"
                if lang_choice == "English"
                else f"දිනය: {today_str} &nbsp;|&nbsp; භාණ්ඩ: {len(full_df)} &nbsp;|&nbsp; ඇස්තමේන්තු වියදම: රු. {total_order_budget:,.0f}"
            )
            render_export_popover(
                bd_clean,
                t["breakdown_title"],
                bd_summary,
                f"StockPulse_Breakdown_{forecast_days}days",
                "Cost_Breakdown",
                t["export_table_btn"],
                lang_choice,
                "breakdown",
            )

        st.markdown('<div style="height: 8px;"></div>', unsafe_allow_html=True)
        st.dataframe(
            full_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "product": "Product" if lang_choice == "English" else "භාණ්ඩය",
                "supplier": "Supplier" if lang_choice == "English" else "සැපයුම්කරු",
                action_col: "Recommendation" if lang_choice == "English" else "නිර්දේශය",
                "current_stock": st.column_config.NumberColumn("On Hand" if lang_choice == "English" else "දැනට තොගය", format="%d"),
                "predicted_sales": st.column_config.NumberColumn(f"{forecast_days}d Demand" if lang_choice == "English" else f"දින {forecast_days} ඉල්ලුම", format="%d"),
                "order_qty": st.column_config.NumberColumn("Order Qty" if lang_choice == "English" else "ඇණවුම", format="%d"),
                "est_order_cost_lkr": st.column_config.NumberColumn("Est. Cost (LKR)" if lang_choice == "English" else "වියදම (LKR)", format="%,.0f"),
                reason_col: "Explanation" if lang_choice == "English" else "විස්තරය",
            },
        )

elif st.session_state.active_view == "audit":
    a_left, a_right = st.columns([1, 1.6], gap="medium")
    with a_left:
        with st.container(border=True):
            st.markdown(
                f'<div class="pane-title">{t["audit_title"]}</div>'
                f'<div class="pane-sub" style="margin-bottom:0.85rem;">{t["audit_sub"]}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="audit-row"><span class="audit-k">{t["audit_orig"]}</span><span class="audit-v">{audit_report["original_rows"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_dup"]}</span><span class="audit-v">{audit_report["duplicates_removed"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_inv"]}</span><span class="audit-v">{audit_report["invalid_dates_removed"] + audit_report["invalid_qty_removed"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_returns"]}</span><span class="audit-v">{audit_report["returns_processed"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_stockouts"]}</span><span class="audit-v">{audit_report["stockout_days_adjusted"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_norm"]}</span><span class="audit-v">{audit_report["merged_name_variants"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_range"]}</span><span class="audit-v">{audit_report["date_range_start"]} → {audit_report["date_range_end"]}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_prods"]}</span><span class="audit-v">{audit_report["unique_products"]} / {audit_report["total_unique_products"]:,}</span></div>'
                f'<div class="audit-row"><span class="audit-k">{t["audit_daily"]}</span><span class="audit-v">{audit_report["final_daily_rows"]:,}</span></div>',
                unsafe_allow_html=True,
            )
    with a_right:
        with st.container(border=True):
            raw_sample_df = raw_df.head(20)
            r_l, r_r = st.columns([3.4, 1.0], vertical_alignment="center")
            with r_l:
                st.markdown(f'<div class="pane-title">{t["raw_sample_title"]}</div>', unsafe_allow_html=True)
            with r_r:
                raw_summary = (
                    f"Generated: {today_str} &nbsp;|&nbsp; Showing first 20 of {len(raw_df):,} rows"
                    if lang_choice == "English"
                    else f"දිනය: {today_str} &nbsp;|&nbsp; මුළු පේළි {len(raw_df):,}න් පළමු පේළි 20"
                )
                render_export_popover(
                    raw_sample_df,
                    t["raw_sample_title"],
                    raw_summary,
                    "StockPulse_Raw_Sample",
                    "Raw_Sample",
                    t["export_table_btn"],
                    lang_choice,
                    "raw_sample",
                )
            st.markdown('<div style="height: 8px;"></div>', unsafe_allow_html=True)
            st.dataframe(raw_sample_df, use_container_width=True, height=380)

else:
    api_key = _get_gemini_api_key()
    remaining_turns = max(0, MAX_CHAT_TURNS - st.session_state.chat_turns_used)

    with st.container(border=True):
        ch_head, ch_btn = st.columns([4.5, 1.0], vertical_alignment="center")
        with ch_head:
            quota_txt = t["chat_quota_badge"].format(rem=remaining_turns, max=MAX_CHAT_TURNS)
            st.markdown(
                f'<div class="pane-title">{t["chat_title"]}</div>'
                f'<div class="pane-sub">{t["chat_sub"]} &nbsp;·&nbsp; <span style="color:#34D399;">{quota_txt}</span></div>',
                unsafe_allow_html=True,
            )
        with ch_btn:
            if st.button(t["chat_clear"], use_container_width=True):
                st.session_state.chat_messages = []
                st.session_state.pending_prompt = None
                st.rerun()

        st.markdown(f'<div class="quick-lbl">{t["chat_quick_lbl"]}</div>', unsafe_allow_html=True)
        q_cols = st.columns(3, gap="small")
        for idx, (btn_label, full_prompt) in enumerate(t["quick_prompts"]):
            with q_cols[idx]:
                if st.button(btn_label, key=f"qp_{idx}", use_container_width=True, disabled=(remaining_turns == 0)):
                    st.session_state.pending_prompt = full_prompt
                    st.rerun()

        st.markdown('<div style="height: 10px;"></div>', unsafe_allow_html=True)

        chat_box = st.container(height=420, border=False)
        with chat_box:
            if not st.session_state.chat_messages:
                with st.chat_message("assistant"):
                    st.markdown(t["chat_welcome"])
            else:
                for msg in st.session_state.chat_messages:
                    with st.chat_message(msg["role"]):
                        st.markdown(msg["content"])
                components.html(
                    """
                    <script>
                    const containers = window.parent.document.querySelectorAll('[data-testid="stVerticalBlock"]');
                    containers.forEach(c => {
                        if (c.scrollHeight > c.clientHeight && c.clientHeight >= 350 && c.clientHeight <= 500) {
                            c.scrollTop = c.scrollHeight;
                        }
                    });
                    </script>
                    """,
                    height=0,
                )

        st.markdown('<div style="height: 6px;"></div>', unsafe_allow_html=True)

        bar_input, bar_lang = st.columns([3.65, 1.35], vertical_alignment="bottom")
        with bar_input:
            with st.form("assistant_input_form", clear_on_submit=True, border=False):
                inp_c1, inp_c2 = st.columns([5.2, 0.95], vertical_alignment="center")
                with inp_c1:
                    typed_prompt = st.text_input(
                        "prompt",
                        placeholder=t["chat_placeholder"],
                        label_visibility="collapsed",
                        disabled=(remaining_turns == 0),
                    )
                with inp_c2:
                    submitted = st.form_submit_button(
                        "යවන්න" if lang_choice == "සිංහල" else "Send",
                        type="primary",
                        use_container_width=True,
                        disabled=(remaining_turns == 0),
                    )

        with bar_lang:
            reply_lang = st.pills(
                "පිළිතුර (Reply):" if lang_choice == "සිංහල" else "Reply in:",
                options=["සිංහල", "English", "Auto"],
                default="සිංහල" if lang_choice == "සිංහල" else "English",
                selection_mode="single",
                key="assistant_reply_lang",
            )
            if not reply_lang:
                reply_lang = "සිංහල" if lang_choice == "සිංහල" else "English"

        if remaining_turns == 0:
            st.warning(t["chat_quota_reached"].format(max=MAX_CHAT_TURNS))

        active_prompt = (typed_prompt.strip() if submitted and typed_prompt.strip() else None) or st.session_state.pending_prompt

        if active_prompt and remaining_turns > 0:
            st.session_state.pending_prompt = None
            with chat_box:
                with st.chat_message("user"):
                    st.markdown(active_prompt)
                with st.chat_message("assistant"):
                    with st.spinner("විශ්ලේෂණය කරමින්..." if lang_choice == "සිංහල" else "Analyzing shop data..."):
                        reply = ask_inventory_assistant(
                            api_key=api_key,
                            chat_history=st.session_state.chat_messages,
                            user_message=active_prompt,
                            rec_df=rec_df,
                            audit_report=audit_report,
                            forecast_days=forecast_days,
                            safety_stock_pct=safety_stock_pct,
                            has_stock=has_stock,
                            reply_language=reply_lang,
                        )
                    st.markdown(reply)

            st.session_state.chat_messages.append({"role": "user", "content": active_prompt})
            st.session_state.chat_messages.append({"role": "assistant", "content": reply})
            st.session_state.chat_turns_used += 1
            st.rerun()