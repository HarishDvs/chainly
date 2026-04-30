import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import os
from pathlib import Path

ROOT       = Path(__file__).parent.parent
OUTPUT_DIR = str(ROOT / "assets")
DATA_DIR   = str(ROOT / "data")

def plot_inventory(df, title_prefix, filename_prefix):
    items = df["item_name"].str.slice(0, 20)  # truncate long names
    x = range(len(items))
    width = 0.25

    # --- Bar chart: stock levels ---
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.bar([i - width for i in x], df["current_stock"], width, label="Current Stock", color="#4C72B0")
    ax.bar([i for i in x], df["reorder_point"], width, label="Reorder Point", color="#DD8452")
    ax.bar([i + width for i in x], df["max_stock"], width, label="Max Stock", color="#55A868")
    ax.set_xticks(list(x))
    ax.set_xticklabels(items, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Units")
    ax.set_title(f"{title_prefix} — Stock Levels by Item")
    ax.legend()
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
    plt.tight_layout()
    out = os.path.join(OUTPUT_DIR, f"{filename_prefix}_stock_bar.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"Saved: {out}")

    # --- Line chart: current stock vs reorder point ---
    fig, ax = plt.subplots(figsize=(14, 5))
    ax.plot(list(x), df["current_stock"], marker="o", label="Current Stock", color="#4C72B0")
    ax.plot(list(x), df["reorder_point"], marker="s", linestyle="--", label="Reorder Point", color="#DD8452")
    ax.fill_between(list(x), df["current_stock"], df["reorder_point"],
                    where=df["current_stock"] < df["reorder_point"],
                    alpha=0.2, color="red", label="Below Reorder")
    ax.set_xticks(list(x))
    ax.set_xticklabels(items, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Units")
    ax.set_title(f"{title_prefix} — Current Stock vs Reorder Point")
    ax.legend()
    plt.tight_layout()
    out = os.path.join(OUTPUT_DIR, f"{filename_prefix}_stock_line.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"Saved: {out}")

    # --- Bar chart: unit cost ---
    fig, ax = plt.subplots(figsize=(14, 5))
    ax.bar(list(x), df["unit_cost"], color="#8172B2")
    ax.set_xticks(list(x))
    ax.set_xticklabels(items, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Unit Cost ($)")
    ax.set_title(f"{title_prefix} — Unit Cost per Item")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"${v:.2f}"))
    plt.tight_layout()
    out = os.path.join(OUTPUT_DIR, f"{filename_prefix}_cost_bar.png")
    plt.savefig(out, dpi=150)
    plt.close()
    print(f"Saved: {out}")


walmart = pd.read_csv(os.path.join(DATA_DIR, "walmart_data.csv"))
inventory = pd.read_csv(os.path.join(DATA_DIR, "test_inventory_2.csv"))

plot_inventory(walmart, "Walmart Data", "walmart")
plot_inventory(inventory, "Test Inventory", "inventory")

print("Done — 6 charts generated.")
