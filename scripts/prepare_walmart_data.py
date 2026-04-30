"""
Downloads M5 Forecasting competition data from Kaggle and produces:
  1. walmart_data.csv       — inventory CSV for Agent 1 upload
  2. walmart_sales_history.json — 90-day sales history for Agent 2

Run once locally, then push both files to EC2.
"""
import kagglehub
import pandas as pd
import json
import os
import random
from pathlib import Path

random.seed(42)

print("Downloading M5 Forecasting data from Kaggle...")
path = kagglehub.competition_download("m5-forecasting-accuracy")
print(f"Downloaded to: {path}")

# ── Load sales data ───────────────────────────────────────────────────────────
sales_path = os.path.join(path, "sales_train_evaluation.csv")
df = pd.read_csv(sales_path)
print(f"Loaded {len(df)} rows from sales_train_evaluation.csv")

# Pick 12 real Walmart items — one from each department for variety
selected = (
    df.groupby("dept_id")
      .apply(lambda x: x.sample(1, random_state=42))
      .reset_index(drop=True)
      .head(12)
)

# Day columns — last 90 days of the 1941-day series
day_cols = [f"d_{i}" for i in range(1852, 1942)]  # last 90 days

# ── Build walmart_data.csv (inventory format for Agent 1) ────────────────────
DEPT_NAMES = {
    "FOODS_1":    "Bakery",
    "FOODS_2":    "Deli & Prepared Foods",
    "FOODS_3":    "Grocery & Pantry",
    "HOBBIES_1":  "Sporting Goods",
    "HOBBIES_2":  "Arts & Crafts",
    "HOUSEHOLD_1":"Cleaning Supplies",
    "HOUSEHOLD_2":"Home Furnishings",
}

inventory_rows = []
sales_history  = {}

for i, row in selected.iterrows():
    item_id  = f"WMT{str(i+1).zfill(3)}"
    dept     = row["dept_id"]
    raw_id   = row["item_id"]

    # Make a readable product name from the raw ID
    parts     = raw_id.split("_")
    dept_label = DEPT_NAMES.get(dept, dept.replace("_", " ").title())
    item_name  = f"{dept_label} Item {parts[-1]}"

    # 90-day daily sales
    daily = [int(row[c]) for c in day_cols if c in row.index]
    avg   = sum(daily) / len(daily) if daily else 5

    # Derive realistic inventory numbers from actual sales velocity
    max_stock     = int(avg * 60)                         # ~2 months max
    reorder_point = int(avg * 14)                         # ~2 weeks safety
    # Make some items critically low for a good demo
    if i % 4 == 0:
        current_stock = random.randint(1, max(2, reorder_point // 5))   # CRITICAL
    elif i % 4 == 1:
        current_stock = random.randint(reorder_point // 3, reorder_point)  # LOW
    else:
        current_stock = random.randint(reorder_point, max_stock)         # HEALTHY

    unit_cost    = round(random.uniform(1.5, 45.0), 2)
    supplier_map = ["SUP001", "SUP002", "SUP003"]
    supplier_id  = supplier_map[i % 3]

    inventory_rows.append({
        "item_id":       item_id,
        "item_name":     item_name,
        "current_stock": current_stock,
        "reorder_point": reorder_point,
        "max_stock":     max_stock,
        "unit_cost":     unit_cost,
        "supplier_id":   supplier_id,
    })

    sales_history[item_id] = daily

# Save inventory CSV
out_dir  = Path(__file__).parent.parent / "data"
inv_path = str(out_dir / "walmart_data.csv")
pd.DataFrame(inventory_rows).to_csv(inv_path, index=False)
print(f"\nSaved inventory CSV: {inv_path}")
print(pd.DataFrame(inventory_rows)[["item_id","item_name","current_stock","reorder_point","max_stock"]])

# Save sales history JSON (for Agent 2)
hist_path = str(out_dir / "walmart_sales_history.json")
with open(hist_path, "w") as f:
    json.dump(sales_history, f, indent=2)
print(f"\nSaved sales history JSON: {hist_path}")
print(f"\nDone! Upload walmart_data.csv to Agent 1 for the demo.")
print(f"Optionally replace backend/data/sample/sales_history.json with walmart_sales_history.json on EC2.")
