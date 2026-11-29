from pathlib import Path
import numpy as np
import pandas as pd

# හැමපාරම එකම random numbers එන්න seed එකක් දානවා (Reproducibility)
np.random.seed(42)

# අවුරුදු 2ක දින පරාසයක් හදාගන්නවා
dates = pd.date_range(start="2024-11-01", end="2026-10-31", freq="D")

# ලංකාවේ කඩේක විවිධ රටා තියෙන භාණ්ඩ 5ක්
products = [
    {"name": "Munchee Cream Cracker", "base": 18, "trend": 0.008, "avurudu": 22, "dec": 15, "school": 0, "stock": 180, "price": 320},
    {"name": "Anchor Milk Powder 400g", "base": 14, "trend": 0.010, "avurudu": 16, "dec": 12, "school": 0, "stock": 95, "price": 1150},
    {"name": "Sunlight Soap 100g", "base": 25, "trend": 0.002, "avurudu": 10, "dec": 8, "school": 0, "stock": 500, "price": 160},
    {"name": "Atlas Exercise Book 80pg", "base": 10, "trend": 0.004, "avurudu": 2, "dec": 20, "school": 28, "stock": 210, "price": 240},
    {"name": "Old Brand Torch Battery", "base": 8, "trend": -0.009, "avurudu": 0, "dec": 0, "school": 0, "stock": 350, "price": 190},
]

rows = []
for p in products:
    for i, d in enumerate(dates):
        # මූලික විකුණුම් + කාලයත් එක්ක වැඩි/අඩු වෙන trend එක
        qty = p["base"] + (p["trend"] * i)

        # සති අන්තයේ (සෙනසුරාදා/ඉරිදා) විකුණුම් 25%කින් වැඩි වෙනවා
        if d.dayofweek in [5, 6]:
            qty *= 1.25

        # ලංකාවේ විශේෂ කාලසීමා වලදී ඉල්ලුම වැඩි වීම
        if d.month == 4 and 1 <= d.day <= 15:        # අවුරුදු සමය
            qty += p["avurudu"]
        if d.month == 12 and 15 <= d.day <= 31:      # නත්තල් / අවුරුදු අවසානය
            qty += p["dec"]
        if d.month == 1 and 1 <= d.day <= 20:        # අලුත් පාසල් වාරය
            qty += p["school"]

        # ස්වභාවික දෛනික වෙනස්වීම් (noise) එකතු කිරීම
        qty = max(0, int(round(qty + np.random.normal(0, 3))))

        # ඇත්ත POS system එකක විකුණුම් 0 වුණ දවස් record වෙන්නේ නැහැ
        if qty == 0:
            continue

        rows.append({
            "Sale Date": d.strftime("%Y-%m-%d"),
            "Item Name": p["name"],
            "Qty Sold": qty,
            "Current Stock": p["stock"],
            "Unit Price (LKR)": p["price"],
        })

# Cold-start භාණ්ඩය: දවස් 10ක විතරක් data තියෙන අලුත් භාණ්ඩයක්
for d in dates[-10:]:
    rows.append({
        "Sale Date": d.strftime("%Y-%m-%d"),
        "Item Name": "New Herbal Shampoo",
        "Qty Sold": int(np.random.randint(2, 7)),
        "Current Stock": 40,
        "Unit Price (LKR)": 850,
    })

df = pd.DataFrame(rows)

# --- ඇත්ත කඩේක වගේ අපිරිසිදුකම් (Messiness) හිතාමතාම එකතු කිරීම ---

# 1. සමහර භාණ්ඩ නම් වල කැපිටල්/සිම්පල් අවුල් සහ අමතර හිස්තැන්
messy_idx = df.sample(frac=0.08, random_state=1).index
df.loc[messy_idx, "Item Name"] = df.loc[messy_idx, "Item Name"].apply(
    lambda x: f"  {x.lower()} " if np.random.rand() > 0.5 else x.upper()
)

# 2. සමහර දින වෙනත් format එකකින් (DD/MM/YYYY)
date_idx = df.sample(frac=0.10, random_state=2).index
df.loc[date_idx, "Sale Date"] = pd.to_datetime(df.loc[date_idx, "Sale Date"]).dt.strftime("%d/%m/%Y")

# 3. හිස් කොටු (Missing values)
df.loc[df.sample(n=8, random_state=3).index, "Sale Date"] = np.nan
df.loc[df.sample(n=12, random_state=4).index, "Qty Sold"] = np.nan

# 4. ඍණ අගයන් (Returns හෝ typing වැරදි)
df.loc[df.sample(n=10, random_state=5).index, "Qty Sold"] = -2

# 5. Duplicate rows 25ක් එකතු කිරීම
duplicates = df.sample(n=25, random_state=6)
df = pd.concat([df, duplicates], ignore_index=True)

# පේළි ටික පිළිවෙළකට නැතුව මිශ්‍ර කිරීම
df = df.sample(frac=1, random_state=7).reset_index(drop=True)

output_path = Path(__file__).resolve().parent / "lanka_shop_messy_sales.xlsx"
df.to_excel(output_path, index=False)

print(f"Done! Messy dataset saved to: {output_path}")
print(f"Total rows created: {len(df)}")