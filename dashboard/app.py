
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import json
from pathlib import Path

# =========================================================
# 1. PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="Zippto Night Owl Dashboard",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded"
)

# =========================================================
# 2. CUSTOM CSS
# =========================================================

st.markdown("""
<style>
.main {
    background-color: #f7f9fc;
}

[data-testid="stMetric"] {
    background-color: white;
    padding: 16px;
    border-radius: 12px;
    border: 1px solid #e6eaf0;
}

[data-testid="stMetricValue"] {
    color: #087f8c;
    font-weight: 700;
}

h1 {
    color: #087f8c;
    font-weight: 800;
}

h2, h3 {
    color: #16324f;
}

[data-testid="stSidebar"] {
    background-color: #edf5f6;
}
</style>
""", unsafe_allow_html=True)

# =========================================================
# 3. HEADER
# =========================================================

st.title("🌙 Zippto Night Owl")
st.markdown(
    "**Midnight Grocery Delivery | Business Performance Dashboard**"
)

st.caption(
    "Performance analysis of night and day grocery orders "
    "across four cities."
)

# =========================================================
# 4. FILE PATHS
# =========================================================

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR.parent / "data"

# =========================================================
# 5. LOAD DATA
# =========================================================

@st.cache_data
def load_data():

    orders = pd.read_csv(
        BASE_DIR / "delivered_orders_since_launch.csv"
    )

    experiment = pd.read_csv(
        BASE_DIR / "experiment_analysis.csv"
    )

    stores = pd.read_csv(
        DATA_DIR / "stores.csv"
    )

    with open(DATA_DIR / "cost_sheet.json", "r") as file:
        cost_sheet = json.load(file)

    # Convert timestamps to IST
    timestamps = pd.to_datetime(
        orders["created_at_ist"],
        errors="coerce"
    )

    if timestamps.dt.tz is None:
        timestamps = timestamps.dt.tz_localize(
            "Asia/Kolkata"
        )
    else:
        timestamps = timestamps.dt.tz_convert(
            "Asia/Kolkata"
        )

    orders["created_at_ist"] = timestamps

    # Date and week
    orders["date"] = timestamps.dt.date

    orders["week"] = (
        timestamps.dt.tz_localize(None)
        .dt.to_period("W")
        .astype(str)
    )

    # Numeric fields
    numeric_columns = [
        "gmv",
        "discount",
        "delivery_fee",
        "net_revenue",
        "rider_cost_per_order",
        "packaging_cost",
        "hour_ist"
    ]

    for column in numeric_columns:
        if column in orders.columns:
            orders[column] = pd.to_numeric(
                orders[column],
                errors="coerce"
            ).fillna(0)

    # Boolean fields
    for column in ["on_time", "night_enabled"]:
        if column in orders.columns:
            orders[column] = (
                orders[column]
                .astype(str)
                .str.lower()
                .map({
                    "true": True,
                    "false": False
                })
                .fillna(False)
            )

    # Experiment data
    experiment["night_orders"] = pd.to_numeric(
        experiment["night_orders"],
        errors="coerce"
    ).fillna(0)

    # Store data
    if "night_enabled" in stores.columns:
        stores["night_enabled"] = (
            stores["night_enabled"]
            .astype(str)
            .str.lower()
            .map({
                "true": True,
                "false": False
            })
            .fillna(False)
        )

    return orders, experiment, stores, cost_sheet


try:
    orders, experiment, stores, cost_sheet = load_data()

except Exception as e:
    st.error(f"Unable to load data: {e}")
    st.stop()


# =========================================================
# 6. COST CONFIGURATION
# =========================================================

gross_margin_rate = float(
    cost_sheet["gross_margin_on_goods"]
)

packaging_cost_per_order = float(
    cost_sheet["packaging_cost_per_order"]
)

store_cost_per_night = float(
    cost_sheet["night_store_cost_per_store_per_night_inr"]
)

# =========================================================
# 7. SIDEBAR FILTERS
# =========================================================

st.sidebar.title("🎛️ Dashboard Filters")

cities = sorted(
    orders["city"].dropna().unique()
)

selected_cities = st.sidebar.multiselect(
    "Select City",
    cities,
    default=cities
)

periods = sorted(
    orders["period"].dropna().unique()
)

selected_periods = st.sidebar.multiselect(
    "Select Hour Band",
    periods,
    default=periods
)

weeks = sorted(
    orders["week"].dropna().unique()
)

selected_weeks = st.sidebar.multiselect(
    "Select Week",
    weeks,
    default=weeks
)

experiment_groups = ["All"] + sorted(
    experiment["experiment_group"].dropna().unique()
)

selected_group = st.sidebar.selectbox(
    "Experiment Group",
    experiment_groups
)

st.sidebar.divider()

st.sidebar.info(
    "Night: 00:00–03:59 IST\n\n"
    "Day: All other hours"
)

# =========================================================
# 8. FILTER ORDERS
# =========================================================

filtered = orders[
    orders["city"].isin(selected_cities)
    & orders["period"].isin(selected_periods)
    & orders["week"].isin(selected_weeks)
].copy()

if selected_group != "All":

    selected_customers = experiment.loc[
        experiment["experiment_group"] == selected_group,
        "customer_id"
    ]

    filtered = filtered[
        filtered["customer_id"].isin(selected_customers)
    ].copy()

# =========================================================
# 9. NIGHT STORE COST
# =========================================================

# Calculate the selected date range.
# Every night-enabled store incurs cost, including
# store-nights with zero orders.

selected_dates = sorted(
    filtered["date"].dropna().unique()
)

# Build calendar dates from selected weeks.
calendar_dates = set()

for week in selected_weeks:

    week_period = pd.Period(week, freq="W-SUN")

    for date in pd.date_range(
        week_period.start_time.date(),
        week_period.end_time.date(),
        freq="D"
    ).date:

        if not orders.empty:
            if orders["date"].min() <= date <= orders["date"].max():
                calendar_dates.add(date)

# Use all night-enabled stores
night_stores = stores[
    stores["night_enabled"] == True
].copy()

# All night orders in the source population
all_night_orders = orders[
    (orders["period"] == "Night")
    & (orders["night_enabled"] == True)
].copy()

selected_store_cost = 0.0

# For the full-population view, include every store-night.
# For filtered customer groups, allocate only the
# proportional cost of store-nights with orders.

for date in sorted(calendar_dates):

    for _, store in night_stores.iterrows():

        if store["city"] not in selected_cities:
            continue

        store_orders = all_night_orders[
            (all_night_orders["store_id"] == store["store_id"])
            & (all_night_orders["date"] == date)
        ]

        matching_orders = filtered[
            (filtered["store_id"] == store["store_id"])
            & (filtered["date"] == date)
            & (filtered["period"] == "Night")
        ]

        if len(store_orders) > 0:

            selected_store_cost += (
                store_cost_per_night
                * len(matching_orders)
                / len(store_orders)
            )

        elif selected_group == "All":

            selected_store_cost += store_cost_per_night


# =========================================================
# 10. KPI CALCULATIONS
# =========================================================

total_orders = len(filtered)

total_gmv = filtered["gmv"].sum()

aov = (
    total_gmv / total_orders
    if total_orders > 0 else 0
)

net_revenue = filtered["net_revenue"].sum()

rider_cost = filtered["rider_cost_per_order"].sum()

packaging_cost = filtered["packaging_cost"].sum()

night_order_count = (
    filtered["period"] == "Night"
).sum()

contribution_margin = (
    net_revenue
    - rider_cost
    - packaging_cost
    - selected_store_cost
)

cm_per_order = (
    contribution_margin / total_orders
    if total_orders > 0 else 0
)

on_time_percentage = (
    filtered["on_time"].mean() * 100
    if total_orders > 0 else 0
)

customer_orders = filtered.groupby(
    "customer_id"
).size()

repeat_rate = (
    (customer_orders >= 2).mean() * 100
    if len(customer_orders) > 0 else 0
)

# =========================================================
# 11. BUSINESS OVERVIEW
# =========================================================

st.header("📊 Business Overview")

col1, col2, col3, col4, col5 = st.columns(5)

col1.metric(
    "Total Orders",
    f"{total_orders:,}"
)

col2.metric(
    "Total GMV",
    f"₹{total_gmv:,.0f}"
)

col3.metric(
    "Average Order Value",
    f"₹{aov:,.2f}"
)

col4.metric(
    "CM per Order",
    f"₹{cm_per_order:,.2f}"
)

col5.metric(
    "On-Time Delivery",
    f"{on_time_percentage:.2f}%"
)

col6, col7, col8 = st.columns(3)

col6.metric(
    "Repeat Customer Rate",
    f"{repeat_rate:.2f}%"
)

col7.metric(
    "Night Orders",
    f"{night_order_count:,}"
)

col8.metric(
    "Contribution Margin",
    f"₹{contribution_margin:,.0f}"
)

st.divider()

# =========================================================
# 12. DAILY ORDER TREND
# =========================================================

st.header("📈 Order Trends")

if not filtered.empty:

    trend = (
        filtered.groupby("date")
        .size()
        .reset_index(name="orders")
    )

    fig = px.line(
        trend,
        x="date",
        y="orders",
        markers=True,
        title="Daily Delivered Orders",
        labels={
            "date": "Date",
            "orders": "Orders"
        }
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )

else:
    st.info("No data available for selected filters.")

# =========================================================
# 13. CITY PERFORMANCE
# =========================================================

st.header("🏙️ City Performance")

if not filtered.empty:

    city_data = (
        filtered.groupby("city")
        .agg(
            orders=("order_id", "count"),
            GMV=("gmv", "sum"),
            AOV=("gmv", "mean"),
            net_revenue=("net_revenue", "sum")
        )
        .reset_index()
    )

    fig = px.bar(
        city_data,
        x="city",
        y="GMV",
        color="city",
        text_auto=".2s",
        title="GMV by City"
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )

    st.dataframe(
        city_data,
        width="stretch",
        hide_index=True
    )

# =========================================================
# 14. HOURLY PERFORMANCE
# =========================================================

st.header("🕒 Hourly Performance")

if not filtered.empty:

    hour_data = (
        filtered.groupby("hour_ist")
        .agg(
            orders=("order_id", "count"),
            GMV=("gmv", "sum"),
            net_revenue=("net_revenue", "sum")
        )
        .reset_index()
        .sort_values("hour_ist")
    )

    fig = px.bar(
        hour_data,
        x="hour_ist",
        y="orders",
        color="orders",
        title="Orders by Hour",
        labels={
            "hour_ist": "Hour (IST)",
            "orders": "Orders"
        }
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )

    st.dataframe(
        hour_data,
        width="stretch",
        hide_index=True
    )

# =========================================================
# 15. NIGHT VS DAY
# =========================================================

st.header("🌙 Night vs Day Performance")

if not filtered.empty:

    period_data = (
        filtered.groupby("period")
        .agg(
            orders=("order_id", "count"),
            GMV=("gmv", "sum"),
            AOV=("gmv", "mean"),
            net_revenue=("net_revenue", "sum")
        )
        .reset_index()
    )

    fig = px.bar(
        period_data,
        x="period",
        y="orders",
        color="period",
        title="Night vs Day Orders"
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )

    st.dataframe(
        period_data,
        width="stretch",
        hide_index=True
    )

# =========================================================
# 16. EXPERIMENT ANALYSIS
# =========================================================

st.header("🧪 Free Delivery Experiment")

experiment_summary = (
    experiment.groupby("experiment_group")
    .agg(
        assigned_users=("customer_id", "count"),
        customers_with_orders=(
            "night_orders",
            lambda x: (x > 0).sum()
        ),
        total_night_orders=("night_orders", "sum"),
        average_orders_per_user=("night_orders", "mean")
    )
    .reset_index()
)

experiment_summary["conversion_pct"] = (
    experiment_summary["customers_with_orders"]
    / experiment_summary["assigned_users"]
    * 100
)

st.dataframe(
    experiment_summary,
    width="stretch",
    hide_index=True
)

fig = px.bar(
    experiment_summary,
    x="experiment_group",
    y="average_orders_per_user",
    color="experiment_group",
    title="Night Orders per Assigned User"
)

st.plotly_chart(
    fig,
    width="stretch"
)

# =========================================================
# 17. ORDER LEVEL DRILL DOWN
# =========================================================

st.header("🔎 Order-Level Drill Down")

if not filtered.empty:

    search_id = st.text_input(
        "Search Order ID",
        placeholder="Enter order ID..."
    )

    detail = filtered.copy()

    if search_id:

        detail = detail[
            detail["order_id"]
            .astype(str)
            .str.contains(
                search_id,
                case=False,
                na=False
            )
        ]

    st.write(
        f"Records found: {len(detail):,}"
    )

    st.dataframe(
        detail.sort_values(
            "created_at_ist",
            ascending=False
        ),
        width="stretch",
        hide_index=True
    )

    st.download_button(
        label="📥 Download Filtered Orders",
        data=detail.to_csv(index=False).encode("utf-8"),
        file_name="zippto_filtered_orders.csv",
        mime="text/csv"
    )

else:

    st.info("No orders found for selected filters.")

# =========================================================
# 18. FOOTER
# =========================================================

st.divider()

st.caption(
    "Zippto Night Owl | Data Analytics Project | "
    "All timestamps are in IST."
)
