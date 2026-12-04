"""
Superstore data prep for the Executive Dashboard.

Reads the Kaggle Superstore CSV, adds calculated fields, and writes
superstore_prepped.csv (used by build_kpi_dashboard.py).

Usage (from the repo root):
    python projects/project-03-executive-dashboard/data/prep_data.py
"""
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent

# Load data
df = pd.read_csv(DATA_DIR / 'Sample - Superstore.csv', encoding='latin-1')

print(f"Loaded {len(df):,} order lines")

# Parse dates
df['Order Date'] = pd.to_datetime(df['Order Date'], format='%m/%d/%Y')
df['Ship Date'] = pd.to_datetime(df['Ship Date'], format='%m/%d/%Y')
print(f"Date range: {df['Order Date'].min().date()} to {df['Order Date'].max().date()}")

# Calendar fields
df['Year'] = df['Order Date'].dt.year
df['Month'] = df['Order Date'].dt.month
df['Month Name'] = df['Order Date'].dt.strftime('%b')
df['Year-Month'] = df['Order Date'].dt.to_period('M').astype(str)
df['Quarter'] = df['Order Date'].dt.quarter
df['Day of Week'] = df['Order Date'].dt.day_name()

# Financial fields
# The dataset has no cost of goods, so "Profit Margin" is Profit / Sales
# (net profit as a share of sales), not a gross margin.
df['Revenue'] = df['Sales']
df['Profit Margin'] = (df['Profit'] / df['Sales']).fillna(0)
df['Profit Margin %'] = (df['Profit Margin'] * 100).round(2)
df['Discount Amount'] = df['Sales'] * df['Discount'] / (1 - df['Discount'])

# Ship days = ship date minus order date (order to ship, not to delivery)
df['Ship Days'] = (df['Ship Date'] - df['Order Date']).dt.days

# Summary stats
print("\nData Summary:")
print(f"  Years: {sorted(df['Year'].unique())}")
print(f"  Regions: {df['Region'].unique().tolist()}")
print(f"  Categories: {df['Category'].unique().tolist()}")
print(f"  Segments: {df['Segment'].unique().tolist()}")
print(f"\n  Total Revenue: ${df['Revenue'].sum():,.2f}")
print(f"  Total Profit: ${df['Profit'].sum():,.2f}")
print(f"  Overall Profit Margin: {df['Profit'].sum() / df['Revenue'].sum() * 100:.1f}%")

# Save prepped data
output_file = DATA_DIR / 'superstore_prepped.csv'
df.to_csv(output_file, index=False)
print(f"\nSaved: {output_file.name}")

# Summary table for KPI cards
summary = {
    'Metric': ['Total Revenue', 'Total Profit', 'Total Orders', 'Avg Order Value', 'Profit Margin %'],
    'Value': [
        f"${df['Revenue'].sum():,.0f}",
        f"${df['Profit'].sum():,.0f}",
        f"{df['Order ID'].nunique():,}",
        f"${df['Revenue'].sum() / df['Order ID'].nunique():,.2f}",
        f"{df['Profit'].sum() / df['Revenue'].sum() * 100:.1f}%"
    ]
}
pd.DataFrame(summary).to_csv(DATA_DIR / 'kpi_summary.csv', index=False)
print("Saved: kpi_summary.csv")
