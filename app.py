from __future__ import annotations

import io
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Customer Sales Report Analyzer", page_icon="📊", layout="wide")

ALIASES = {
    "date": ["date", "order date", "invoice date", "sales date", "transaction date", "created at"],
    "revenue": ["revenue", "sales", "sales amount", "total sales", "amount", "net sales", "total amount", "line total"],
    "order_id": ["order id", "order number", "order no", "invoice", "invoice id", "transaction id", "receipt number"],
    "quantity": ["quantity", "qty", "units", "items sold", "unit count"],
    "product": ["product", "product name", "item", "item name", "sku", "description"],
}


def clean_name(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).strip().lower()).strip()


def read_xml(file) -> pd.DataFrame:
    root = ET.parse(file).getroot()
    rows = []
    for element in root.iter():
        children = list(element)
        if children and all(len(list(child)) == 0 for child in children):
            rows.append({child.tag.split("}")[-1]: child.text for child in children})
    if not rows:
        raise ValueError("No repeated row-like XML elements were found.")
    return pd.DataFrame(rows)


def read_upload(file) -> pd.DataFrame:
    suffix = Path(file.name).suffix.lower()
    raw = file.getvalue()
    if suffix == ".csv":
        try:
            return pd.read_csv(io.BytesIO(raw))
        except UnicodeDecodeError:
            return pd.read_csv(io.BytesIO(raw), encoding="latin-1")
    if suffix in [".xlsx", ".xls"]:
        return pd.read_excel(io.BytesIO(raw))
    if suffix == ".json":
        data = json.loads(raw.decode("utf-8-sig"))
        if isinstance(data, dict):
            for key in ("data", "rows", "records", "sales"):
                if key in data and isinstance(data[key], list):
                    data = data[key]
                    break
            else:
                data = [data]
        return pd.json_normalize(data)
    if suffix == ".xml":
        return read_xml(io.BytesIO(raw))
    raise ValueError("Unsupported file type.")


def suggest_column(columns, field):
    normalized = {col: clean_name(col) for col in columns}
    aliases = [clean_name(x) for x in ALIASES[field]]
    for alias in aliases:
        for col, name in normalized.items():
            if name == alias:
                return col
    for alias in aliases:
        for col, name in normalized.items():
            if alias in name or name in alias:
                return col
    return None


def numeric_series(series):
    if series is None:
        return None
    cleaned = series.astype(str).str.replace(r"[$£€,\\s]", "", regex=True).str.replace(",", "", regex=False)
    return pd.to_numeric(cleaned, errors="coerce")


st.title("📊 Customer Sales Report Analyzer")
st.caption("Upload different customers' sales reports and compare them in one consolidated dashboard.")

uploads = st.file_uploader(
    "Upload one or more customer sales reports",
    type=["csv", "xlsx", "xls", "json", "xml"],
    accept_multiple_files=True,
    help="You can mix supported formats in the same upload.",
)

if not uploads:
    st.info("Start by uploading two or more customer reports. The app will combine them and show a side-by-side comparison.")
    st.markdown("**Supported formats:** CSV, XLSX, XLS, JSON, XML")
    st.stop()

prepared = []
errors = []
for upload in uploads:
    try:
        frame = read_upload(upload)
        if frame.empty:
            errors.append(f"{upload.name}: file contains no rows")
            continue
        frame.columns = [str(c).strip() for c in frame.columns]
        prepared.append({"filename": upload.name, "frame": frame})
    except Exception as exc:
        errors.append(f"{upload.name}: {exc}")

for error in errors:
    st.warning(error)

if not prepared:
    st.error("No readable reports were found.")
    st.stop()

st.subheader("1. Confirm customer names and column mappings")
st.caption("The app suggests which columns contain sales data. Review each report because customer templates may differ.")
normalized_frames = []

for idx, item in enumerate(prepared):
    frame = item["frame"]
    filename = item["filename"]
    with st.expander(f"📄 {filename} · {len(frame):,} rows", expanded=(len(prepared) == 1)):
        default_customer = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
        customer = st.text_input("Customer name", value=default_customer, key=f"customer_{idx}")
        cols = ["— Not available —"] + list(frame.columns)

        mapping = {}
        for field, label in [
            ("date", "Date"),
            ("revenue", "Sales / revenue amount"),
            ("order_id", "Order ID (optional)"),
            ("quantity", "Quantity / units (optional)"),
            ("product", "Product (optional)"),
        ]:
            suggestion = suggest_column(frame.columns, field)
            default_index = cols.index(suggestion) if suggestion in cols else 0
            selected = st.selectbox(label, cols, index=default_index, key=f"{field}_{idx}")
            mapping[field] = None if selected == cols[0] else selected

        st.dataframe(frame.head(5), use_container_width=True)
        if mapping["revenue"] is None:
            st.error("A sales/revenue column is required for this report.")
            continue

        out = pd.DataFrame()
        out["customer"] = [customer or default_customer] * len(frame)
        out["source_file"] = [filename] * len(frame)
        out["revenue"] = numeric_series(frame[mapping["revenue"]])
        out["date"] = pd.to_datetime(frame[mapping["date"]], errors="coerce") if mapping["date"] else pd.NaT
        out["order_id"] = frame[mapping["order_id"]].astype(str) if mapping["order_id"] else None
        out["quantity"] = numeric_series(frame[mapping["quantity"]]) if mapping["quantity"] else 0
        out["product"] = frame[mapping["product"]].astype(str) if mapping["product"] else None
        normalized_frames.append(out)

if not normalized_frames:
    st.error("No reports have a valid sales/revenue column. Select the correct column above.")
    st.stop()

data = pd.concat(normalized_frames, ignore_index=True)
data["revenue"] = data["revenue"].fillna(0)
data["quantity"] = data["quantity"].fillna(0)

st.subheader("2. Compare customers")
summary_rows = []
for customer, group in data.groupby("customer", dropna=False):
    valid_orders = group["order_id"].dropna()
    order_count = valid_orders[valid_orders.ne("nan")].nunique() if len(valid_orders) else len(group)
    total_sales = group["revenue"].sum()
    summary_rows.append({
        "Customer": customer,
        "Total sales": total_sales,
        "Orders / rows": order_count,
        "Units sold": group["quantity"].sum(),
        "Average order value": total_sales / order_count if order_count else 0,
        "Report files": group["source_file"].nunique(),
    })
summary = pd.DataFrame(summary_rows).sort_values("Total sales", ascending=False)

currency = st.selectbox("Display currency", ["USD ($)", "EUR (€)", "GBP (£)", "Other / not specified"], index=0)
symbol = {"USD ($)": "$", "EUR (€)": "€", "GBP (£)": "£", "Other / not specified": ""}[currency]
total_sales = data["revenue"].sum()
total_orders = summary["Orders / rows"].sum()
total_customers = summary["Customer"].nunique()
total_units = data["quantity"].sum()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Customers", f"{total_customers:,}")
c2.metric("Combined sales", f"{symbol}{total_sales:,.2f}")
c3.metric("Orders / rows", f"{total_orders:,.0f}")
c4.metric("Units sold", f"{total_units:,.0f}")

left, right = st.columns([1.25, 1])
with left:
    st.markdown("**Sales by customer**")
    chart = alt.Chart(summary).mark_bar().encode(
        x=alt.X("Total sales:Q", title="Total sales"),
        y=alt.Y("Customer:N", sort="-x", title=None),
        tooltip=["Customer", alt.Tooltip("Total sales:Q", format=",.2f"), "Orders / rows", "Units sold"],
    ).properties(height=max(220, 42 * len(summary)))
    st.altair_chart(chart, use_container_width=True)
with right:
    st.markdown("**Customer comparison**")
    display = summary.copy()
    for col in ["Total sales", "Average order value"]:
        display[col] = display[col].map(lambda x: f"{symbol}{x:,.2f}")
    display["Units sold"] = display["Units sold"].map(lambda x: f"{x:,.0f}")
    st.dataframe(display, hide_index=True, use_container_width=True)

dated = data.dropna(subset=["date"]).copy()
if not dated.empty:
    dated["Month"] = dated["date"].dt.to_period("M").astype(str)
    monthly = dated.groupby(["Month", "customer"], as_index=False)["revenue"].sum()
    st.markdown("**Monthly sales trend**")
    trend = alt.Chart(monthly).mark_line(point=True).encode(
        x=alt.X("Month:N", title="Month"),
        y=alt.Y("revenue:Q", title="Sales"),
        color=alt.Color("customer:N", title="Customer"),
        tooltip=["Month", "customer", alt.Tooltip("revenue:Q", format=",.2f")],
    ).properties(height=300)
    st.altair_chart(trend, use_container_width=True)
else:
    st.info("Monthly trend is unavailable because no valid date columns were mapped.")

st.subheader("3. Combined data")
st.dataframe(data, use_container_width=True, hide_index=True)
csv_bytes = data.to_csv(index=False).encode("utf-8-sig")
st.download_button("Download combined data (CSV)", data=csv_bytes, file_name="combined_customer_sales.csv", mime="text/csv")

st.caption("MVP note: totals are only directly comparable when reports use the same currency, tax basis, and reporting period. This version does not convert currencies or reconcile differing accounting definitions.")
