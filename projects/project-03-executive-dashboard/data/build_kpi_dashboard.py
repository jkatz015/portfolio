"""
Executive KPI Dashboard Generator
=================================
Generates a one-page HTML dashboard (index.html) from the Superstore data.
Run prep_data.py first.

Usage (from the repo root):
    python projects/project-03-executive-dashboard/data/build_kpi_dashboard.py

Output:
    - ../index.html
    - ../reports/kpi_metrics.csv, region_metrics.csv, category_metrics.csv
"""

import pandas as pd
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
PROJECT_DIR = DATA_DIR.parent

# Load prepared data
df = pd.read_csv(DATA_DIR / 'superstore_prepped.csv')
df['Order Date'] = pd.to_datetime(df['Order Date'])

print(f"Building KPI Dashboard from {len(df):,} order lines...")

# ============================================================
# CALCULATE KPIs
# ============================================================

# Overall metrics
total_revenue = df['Revenue'].sum()
total_profit = df['Profit'].sum()
total_orders = df['Order ID'].nunique()
total_customers = df['Customer ID'].nunique()
avg_order_value = total_revenue / total_orders
overall_margin = (total_profit / total_revenue) * 100

# Year-over-Year comparison (most recent year in the data vs the year before it)
years = sorted(df['Year'].unique())
current_year = years[-1]
prior_year = years[-2] if len(years) > 1 else current_year

cy_revenue = df[df['Year'] == current_year]['Revenue'].sum()
py_revenue = df[df['Year'] == prior_year]['Revenue'].sum()
yoy_growth = ((cy_revenue - py_revenue) / py_revenue * 100) if py_revenue > 0 else 0

cy_profit = df[df['Year'] == current_year]['Profit'].sum()
py_profit = df[df['Year'] == prior_year]['Profit'].sum()
profit_yoy = ((cy_profit - py_profit) / py_profit * 100) if py_profit > 0 else 0

# By Region
region_metrics = df.groupby('Region').agg({
    'Revenue': 'sum',
    'Profit': 'sum',
    'Order ID': 'nunique'
}).round(2)
region_metrics['Margin %'] = (region_metrics['Profit'] / region_metrics['Revenue'] * 100).round(1)
region_metrics = region_metrics.sort_values('Revenue', ascending=False)

# By Category
category_metrics = df.groupby('Category').agg({
    'Revenue': 'sum',
    'Profit': 'sum',
    'Order ID': 'nunique'
}).round(2)
category_metrics['Margin %'] = (category_metrics['Profit'] / category_metrics['Revenue'] * 100).round(1)
category_metrics = category_metrics.sort_values('Revenue', ascending=False)

# By Segment
segment_metrics = df.groupby('Segment').agg({
    'Revenue': 'sum',
    'Profit': 'sum',
    'Order ID': 'nunique'
}).round(2)
segment_metrics['Margin %'] = (segment_metrics['Profit'] / segment_metrics['Revenue'] * 100).round(1)
segment_metrics = segment_metrics.sort_values('Revenue', ascending=False)

# Monthly Trend
monthly = df.groupby(['Year', 'Month']).agg({
    'Revenue': 'sum',
    'Profit': 'sum'
}).round(2).reset_index()
monthly['Year-Month'] = monthly['Year'].astype(str) + '-' + monthly['Month'].astype(str).str.zfill(2)

# Top 10 Customers
top_customers = df.groupby(['Customer ID', 'Customer Name']).agg({
    'Revenue': 'sum',
    'Profit': 'sum',
    'Order ID': 'nunique'
}).round(2).reset_index()
top_customers = top_customers.sort_values('Revenue', ascending=False).head(10)

# Top 10 Products by Revenue
top_products = df.groupby('Product Name').agg({
    'Revenue': 'sum',
    'Profit': 'sum',
    'Quantity': 'sum'
}).round(2).reset_index()
top_products = top_products.sort_values('Revenue', ascending=False).head(10)

# Shipping Performance
avg_ship_days = df['Ship Days'].mean()
ship_mode_metrics = df.groupby('Ship Mode').agg({
    'Ship Days': 'mean',
    'Order ID': 'nunique',
    'Revenue': 'sum'
}).round(2)
ship_mode_metrics = ship_mode_metrics.sort_values('Revenue', ascending=False)

# ============================================================
# GENERATE HTML DASHBOARD
# ============================================================

def format_currency(val):
    sign = '-' if val < 0 else ''
    a = abs(val)
    if a >= 1_000_000:
        return f"{sign}${a/1_000_000:.1f}M"
    elif a >= 1_000:
        return f"{sign}${a/1_000:.1f}K"
    else:
        return f"{sign}${a:,.0f}"

def format_days(val):
    # Same Day orders average 0.04 days; show that as "<0.1" rather than "0.0"
    if 0 < val < 0.05:
        return "&lt;0.1"
    return f"{val:.1f}"

def trend_indicator(val):
    if val > 0:
        return f'<span class="trend-up">▲ {val:.1f}%</span>'
    elif val < 0:
        return f'<span class="trend-down">▼ {abs(val):.1f}%</span>'
    else:
        return f'<span class="trend-flat">● {val:.1f}%</span>'

# Create bar chart HTML (CSS-based)
def create_bar_chart(data, value_col, label_col, max_val=None):
    if max_val is None:
        max_val = data[value_col].max()

    html = '<div class="bar-chart">'
    for _, row in data.iterrows():
        pct = (row[value_col] / max_val * 100) if max_val > 0 else 0
        html += f'''
        <div class="bar-row">
            <div class="bar-label">{row[label_col]}</div>
            <div class="bar-container">
                <div class="bar" style="width: {pct}%"></div>
            </div>
            <div class="bar-value">{format_currency(row[value_col])}</div>
        </div>
        '''
    html += '</div>'
    return html

def create_trend_svg(data):
    """Monthly revenue line chart as inline SVG (data = rows with Year, Month, Revenue)."""
    w, h = 900, 280
    left, right, top, bottom = 70, 20, 15, 35
    pw, ph = w - left - right, h - top - bottom
    n = len(data)
    vals = data['Revenue'].tolist()
    ymax = max(vals)
    step = 10 ** (len(str(int(ymax))) - 1) / 2
    ymax = (int(ymax // step) + 1) * step

    def xy(i, v):
        x = left + (pw * i / (n - 1) if n > 1 else 0)
        y = top + ph * (1 - v / ymax)
        return x, y

    pts = [xy(i, v) for i, v in enumerate(vals)]
    line = ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)
    area = f'{left},{top + ph} ' + line + f' {pts[-1][0]:.1f},{top + ph}'
    svg = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" '
           f'aria-label="Monthly revenue, {years[0]} to {years[-1]}" style="max-width:100%;height:auto">']
    for k in range(5):
        v = ymax * k / 4
        y = top + ph * (1 - k / 4)
        svg.append(f'<line x1="{left}" y1="{y:.1f}" x2="{w-right}" y2="{y:.1f}" stroke="#e0e0e0" stroke-width="1"/>')
        svg.append(f'<text x="{left-8}" y="{y+4:.1f}" text-anchor="end" font-size="12" fill="#666">{format_currency(v)}</text>')
    svg.append(f'<polygon points="{area}" fill="#e8f5e9"/>')
    svg.append(f'<polyline points="{line}" fill="none" stroke="#4CAF50" stroke-width="2.5" stroke-linejoin="round"/>')
    for i, ((x, y), (_, r)) in enumerate(zip(pts, data.iterrows())):
        svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="#4CAF50">'
                   f'<title>{int(r["Year"])}-{int(r["Month"]):02d}: {format_currency(r["Revenue"])}</title></circle>')
        if int(r['Month']) == 1:
            svg.append(f'<text x="{x:.1f}" y="{h-10}" text-anchor="middle" font-size="12" fill="#666">{int(r["Year"])}</text>')
    svg.append('</svg>')
    return ''.join(svg)

trend_svg = create_trend_svg(monthly)
peak = monthly.loc[monthly['Revenue'].idxmax()]
trend_note = (f"Peak month: {int(peak['Year'])}-{int(peak['Month']):02d} "
              f"({format_currency(peak['Revenue'])}). Hover a point for the month's value.")

# Region chart data
region_chart_data = region_metrics.reset_index()

# Category chart data
category_chart_data = category_metrics.reset_index()

# Segment chart data
segment_chart_data = segment_metrics.reset_index()

# Order lines (rows) in the data
n_lines = len(df)

html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Executive Sales &amp; Profit Dashboard</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: Arial, sans-serif;
            background: #f5f5f5;
            color: #333;
            min-height: 100vh;
            padding: 20px;
        }}

        .dashboard {{
            max-width: 1400px;
            margin: 0 auto;
        }}

        .header {{
            text-align: center;
            padding: 30px 0;
            border-bottom: 2px solid #4CAF50;
            margin-bottom: 30px;
        }}

        .header h1 {{
            font-size: 2.5em;
            font-weight: 400;
            margin-bottom: 10px;
            color: #333;
        }}

        .header .subtitle {{
            color: #666;
            font-size: 1.1em;
        }}

        .back-link {{
            display: inline-block;
            color: #388e3c;
            text-decoration: none;
            margin-bottom: 10px;
        }}

        .back-link:hover {{
            text-decoration: underline;
        }}

        .byline {{
            color: #666;
            margin-top: 6px;
        }}

        .intro {{
            max-width: 800px;
            margin: 15px auto 0;
            color: #444;
            line-height: 1.5;
        }}

        .timestamp {{
            color: #666;
            font-size: 0.9em;
            margin-top: 10px;
        }}

        .timestamp a, .footer a, .definitions a {{
            color: #388e3c;
        }}

        .definitions {{
            font-size: 0.9em;
            color: #444;
            line-height: 1.6;
        }}

        .definitions p {{
            margin-bottom: 6px;
        }}

        .note {{
            font-size: 0.85em;
            color: #666;
            margin-top: 12px;
        }}

        /* KPI Cards */
        .kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}

        .kpi-card {{
            background: white;
            border-radius: 8px;
            padding: 25px;
            text-align: center;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            transition: transform 0.2s, box-shadow 0.2s;
        }}

        .kpi-card:hover {{
            transform: translateY(-3px);
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }}

        .kpi-label {{
            font-size: 0.85em;
            color: #666;
            text-transform: uppercase;
            letter-spacing: 1px;
            margin-bottom: 10px;
        }}

        .kpi-value {{
            font-size: 2.2em;
            font-weight: 600;
            color: #333;
            margin-bottom: 8px;
        }}

        .kpi-subtext {{
            font-size: 0.85em;
            color: #999;
        }}

        .trend-up {{
            color: #4CAF50;
            font-weight: 600;
        }}

        .trend-down {{
            color: #d32f2f;
            font-weight: 600;
        }}

        .trend-flat {{
            color: #f57c00;
        }}

        /* Section styling */
        .section {{
            background: white;
            border-radius: 8px;
            padding: 25px;
            margin-bottom: 25px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}

        .section h2 {{
            font-size: 1.3em;
            font-weight: 500;
            color: #333;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #4CAF50;
        }}

        /* Grid layouts */
        .two-col {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
            gap: 25px;
        }}

        .three-col {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 25px;
        }}

        /* Bar chart styling */
        .bar-chart {{
            width: 100%;
        }}

        .bar-row {{
            display: flex;
            align-items: center;
            margin-bottom: 12px;
        }}

        .bar-label {{
            width: 100px;
            font-size: 0.9em;
            color: #666;
            flex-shrink: 0;
        }}

        .bar-container {{
            flex-grow: 1;
            height: 24px;
            background: #e8f5e9;
            border-radius: 4px;
            margin: 0 15px;
            overflow: hidden;
        }}

        .bar {{
            height: 100%;
            background: #4CAF50;
            border-radius: 4px;
            transition: width 0.5s ease;
        }}

        .bar-value {{
            width: 80px;
            text-align: right;
            font-size: 0.9em;
            color: #333;
            font-weight: 500;
        }}

        /* Tables */
        table {{
            width: 100%;
            border-collapse: collapse;
        }}

        th {{
            text-align: left;
            padding: 12px 15px;
            background: #4CAF50;
            color: white;
            font-weight: 500;
            font-size: 0.85em;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        td {{
            padding: 12px 15px;
            border-bottom: 1px solid #ddd;
            color: #333;
        }}

        tr:hover td {{
            background: #f5f5f5;
        }}

        .text-right {{
            text-align: right;
        }}

        .positive {{
            color: #388e3c;
        }}

        .negative {{
            color: #d32f2f;
        }}

        /* Footer */
        .footer {{
            text-align: center;
            padding: 30px;
            color: #999;
            font-size: 0.9em;
            border-top: 1px solid #ddd;
            margin-top: 30px;
        }}

        /* Responsive */
        @media (max-width: 768px) {{
            .kpi-grid {{
                grid-template-columns: repeat(2, 1fr);
            }}

            .two-col, .three-col {{
                grid-template-columns: 1fr;
            }}

            .bar-label {{
                width: 70px;
                font-size: 0.8em;
            }}
        }}
    </style>
</head>
<body>
    <div class="dashboard">
        <div class="header">
            <a class="back-link" href="../../">&larr; Back to portfolio</a>
            <h1>Executive Sales &amp; Profit Dashboard</h1>
            <div class="subtitle">Sales and profitability overview | {years[0]}&ndash;{years[-1]}</div>
            <div class="byline">Jonathan Katzmark</div>
            <p class="intro">A one-page executive view of a retailer's sales and profitability: headline numbers,
            how revenue has moved month to month, which regions and product categories earn the most profit,
            and who the biggest customers and products are.</p>
            <div class="timestamp">Data: <a href="https://www.kaggle.com/datasets/vivek468/superstore-dataset-final">Kaggle Superstore dataset</a>
            ({years[0]}&ndash;{years[-1]}, {n_lines:,} order lines)</div>
        </div>

        <!-- KPI Cards -->
        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-label">Total Revenue</div>
                <div class="kpi-value">{format_currency(total_revenue)}</div>
                <div class="kpi-subtext">{trend_indicator(yoy_growth)} {current_year} vs {prior_year}</div>
                <div class="kpi-subtext">{current_year}: {format_currency(cy_revenue)}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Total Profit</div>
                <div class="kpi-value">{format_currency(total_profit)}</div>
                <div class="kpi-subtext">{trend_indicator(profit_yoy)} {current_year} vs {prior_year}</div>
                <div class="kpi-subtext">{current_year}: {format_currency(cy_profit)}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Profit Margin</div>
                <div class="kpi-value">{overall_margin:.1f}%</div>
                <div class="kpi-subtext">Profit &divide; sales</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Total Orders</div>
                <div class="kpi-value">{total_orders:,}</div>
                <div class="kpi-subtext">{total_customers:,} customers</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Avg Order Value</div>
                <div class="kpi-value">${avg_order_value:,.0f}</div>
                <div class="kpi-subtext">Per order</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Avg Ship Days</div>
                <div class="kpi-value">{avg_ship_days:.1f}</div>
                <div class="kpi-subtext">Order to ship</div>
            </div>
        </div>

        <!-- Definitions -->
        <div class="section definitions">
            <p><strong>Profit Margin</strong> = total profit &divide; total sales. The dataset has no cost of goods,
            so this is profit as a share of sales, not a gross margin.</p>
            <p><strong>Ship Days</strong> = ship date minus order date (how long an order waits before it ships;
            delivery dates are not in the data).</p>
            <p><strong>Revenue</strong> = the dataset's Sales column. <strong>Orders</strong> are distinct order IDs;
            the data has {n_lines:,} order lines across {total_orders:,} orders.
            <strong>YoY</strong> compares {current_year} with {prior_year}.</p>
        </div>

        <!-- Revenue Trend -->
        <div class="section">
            <h2>Monthly Revenue Trend</h2>
            {trend_svg}
            <div class="note">{trend_note}</div>
        </div>

        <!-- Revenue Breakdown -->
        <div class="three-col">
            <div class="section">
                <h2>Revenue by Region</h2>
                {create_bar_chart(region_chart_data, 'Revenue', 'Region')}
            </div>
            <div class="section">
                <h2>Revenue by Category</h2>
                {create_bar_chart(category_chart_data, 'Revenue', 'Category')}
            </div>
            <div class="section">
                <h2>Revenue by Segment</h2>
                {create_bar_chart(segment_chart_data, 'Revenue', 'Segment')}
            </div>
        </div>

        <!-- Profit by Category -->
        <div class="section">
            <h2>Profit by Category</h2>
            {create_bar_chart(category_chart_data.sort_values('Profit', ascending=False), 'Profit', 'Category')}
            <div class="note">Technology and Office Supplies earn most of the profit; Furniture sells almost as much as either but earns far less profit (see Margin % below).</div>
        </div>

        <!-- Detailed Tables -->
        <div class="two-col">
            <div class="section">
                <h2>Regional Performance</h2>
                <table>
                    <thead>
                        <tr>
                            <th>Region</th>
                            <th class="text-right">Revenue</th>
                            <th class="text-right">Profit</th>
                            <th class="text-right">Margin %</th>
                            <th class="text-right">Orders</th>
                        </tr>
                    </thead>
                    <tbody>
"""

for region, row in region_metrics.iterrows():
    margin_class = 'positive' if row['Margin %'] > 10 else ('negative' if row['Margin %'] < 5 else '')
    html += f"""
                        <tr>
                            <td>{region}</td>
                            <td class="text-right">{format_currency(row['Revenue'])}</td>
                            <td class="text-right">{format_currency(row['Profit'])}</td>
                            <td class="text-right {margin_class}">{row['Margin %']:.1f}%</td>
                            <td class="text-right">{int(row['Order ID']):,}</td>
                        </tr>
    """

html += """
                    </tbody>
                </table>
            </div>

            <div class="section">
                <h2>Category Performance</h2>
                <table>
                    <thead>
                        <tr>
                            <th>Category</th>
                            <th class="text-right">Revenue</th>
                            <th class="text-right">Profit</th>
                            <th class="text-right">Margin %</th>
                            <th class="text-right">Orders</th>
                        </tr>
                    </thead>
                    <tbody>
"""

for category, row in category_metrics.iterrows():
    margin_class = 'positive' if row['Margin %'] > 10 else ('negative' if row['Margin %'] < 5 else '')
    html += f"""
                        <tr>
                            <td>{category}</td>
                            <td class="text-right">{format_currency(row['Revenue'])}</td>
                            <td class="text-right">{format_currency(row['Profit'])}</td>
                            <td class="text-right {margin_class}">{row['Margin %']:.1f}%</td>
                            <td class="text-right">{int(row['Order ID']):,}</td>
                        </tr>
    """

html += """
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Top Customers -->
        <div class="section">
            <h2>Top 10 Customers by Revenue</h2>
            <table>
                <thead>
                    <tr>
                        <th>Customer</th>
                        <th class="text-right">Revenue</th>
                        <th class="text-right">Profit</th>
                        <th class="text-right">Margin %</th>
                        <th class="text-right">Orders</th>
                    </tr>
                </thead>
                <tbody>
"""

for _, row in top_customers.iterrows():
    margin = (row['Profit'] / row['Revenue'] * 100) if row['Revenue'] > 0 else 0
    margin_class = 'positive' if margin > 10 else ('negative' if margin < 5 else '')
    html += f"""
                    <tr>
                        <td>{row['Customer Name']}</td>
                        <td class="text-right">{format_currency(row['Revenue'])}</td>
                        <td class="text-right">{format_currency(row['Profit'])}</td>
                        <td class="text-right {margin_class}">{margin:.1f}%</td>
                        <td class="text-right">{int(row['Order ID']):,}</td>
                    </tr>
    """

html += """
                </tbody>
            </table>
        </div>

        <!-- Top Products -->
        <div class="section">
            <h2>Top 10 Products by Revenue</h2>
            <table>
                <thead>
                    <tr>
                        <th>Product</th>
                        <th class="text-right">Revenue</th>
                        <th class="text-right">Profit</th>
                        <th class="text-right">Units Sold</th>
                    </tr>
                </thead>
                <tbody>
"""

for _, row in top_products.iterrows():
    profit_class = 'positive' if row['Profit'] > 0 else 'negative'
    html += f"""
                    <tr>
                        <td>{row['Product Name'][:50]}{'...' if len(row['Product Name']) > 50 else ''}</td>
                        <td class="text-right">{format_currency(row['Revenue'])}</td>
                        <td class="text-right {profit_class}">{format_currency(row['Profit'])}</td>
                        <td class="text-right">{int(row['Quantity']):,}</td>
                    </tr>
    """

html += """
                </tbody>
            </table>
        </div>

        <!-- Shipping Performance -->
        <div class="section">
            <h2>Shipping Performance by Mode</h2>
            <table>
                <thead>
                    <tr>
                        <th>Ship Mode</th>
                        <th class="text-right">Avg Days to Ship</th>
                        <th class="text-right">Orders</th>
                        <th class="text-right">Revenue</th>
                    </tr>
                </thead>
                <tbody>
"""

for mode, row in ship_mode_metrics.iterrows():
    html += f"""
                    <tr>
                        <td>{mode}</td>
                        <td class="text-right">{format_days(row['Ship Days'])}</td>
                        <td class="text-right">{int(row['Order ID']):,}</td>
                        <td class="text-right">{format_currency(row['Revenue'])}</td>
                    </tr>
    """

html += f"""
                </tbody>
            </table>
        </div>

        <div class="footer">
            <p>Margin % is shown in green above 10% and red below 5%. Orders in a breakdown count distinct orders in that group, so an order with items in several categories or regions appears in each. Data period: {years[0]}&ndash;{years[-1]} | {n_lines:,} order lines analyzed</p>
            <p style="margin-top: 10px;">Built with Python (pandas) by Jonathan Katzmark |
            <a href="https://github.com/jkatz015/portfolio/tree/main/projects/project-03-executive-dashboard">View the code on GitHub</a> |
            <a href="../../">&larr; Back to portfolio</a></p>
        </div>
    </div>
</body>
</html>
"""

# ============================================================
# SAVE OUTPUTS
# ============================================================

output_dir = PROJECT_DIR / 'reports'
output_dir.mkdir(parents=True, exist_ok=True)

# Save HTML dashboard (this is the live page)
html_file = PROJECT_DIR / 'index.html'
with open(html_file, 'w', encoding='utf-8') as f:
    f.write(html)
print(f"Saved: {html_file}")

# Save KPI metrics CSV
kpi_data = {
    'Metric': [
        'Total Revenue',
        'Total Profit',
        'Profit Margin %',
        'Total Orders',
        'Total Customers',
        'Avg Order Value',
        f'YoY Revenue Growth % ({current_year} vs {prior_year})',
        f'YoY Profit Growth % ({current_year} vs {prior_year})',
        'Avg Ship Days (order to ship)'
    ],
    'Value': [
        f"${total_revenue:,.2f}",
        f"${total_profit:,.2f}",
        f"{overall_margin:.1f}%",
        f"{total_orders:,}",
        f"{total_customers:,}",
        f"${avg_order_value:,.2f}",
        f"{yoy_growth:.1f}%",
        f"{profit_yoy:.1f}%",
        f"{avg_ship_days:.1f}"
    ]
}
pd.DataFrame(kpi_data).to_csv(output_dir / 'kpi_metrics.csv', index=False)
print(f"Saved: {output_dir / 'kpi_metrics.csv'}")

# Save detailed breakdown CSVs
region_metrics.to_csv(output_dir / 'region_metrics.csv')
print(f"Saved: {output_dir / 'region_metrics.csv'}")

category_metrics.to_csv(output_dir / 'category_metrics.csv')
print(f"Saved: {output_dir / 'category_metrics.csv'}")

print(f"\n{'='*60}")
print("DASHBOARD BUILD COMPLETE")
print(f"{'='*60}")
print(f"Order lines analyzed: {len(df):,}")
print(f"Date Range: {years[0]} - {years[-1]}")
print(f"Output: {html_file.name} and reports/*.csv")
print(f"{'='*60}")
