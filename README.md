# Customer Sales Report Analyzer

A web dashboard for uploading sales reports from multiple customers—even when the files use different formats—and comparing the results on one page.

## MVP features
- Upload multiple reports in one batch.
- Read CSV, Excel (.xlsx/.xls), JSON, and XML files.
- Infer common sales columns (date, revenue, order ID, quantity, product); review and override mappings when needed.
- Use the filename as the default customer name; edit customer names in the dashboard.
- Compare total sales, orders, units, and average order value across customers.
- View a consolidated comparison table and monthly sales trend.
- Download the combined normalized dataset as CSV.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy
The simplest first deployment is Streamlit Community Cloud:
1. Push this repository to GitHub.
2. Sign in to https://share.streamlit.io/ with GitHub.
3. Select this repository, branch `main`, and file `app.py`.
4. Deploy.

No server or local installation is needed for the hosted version. For confidential customer data, review the hosting provider's data-handling terms and use an approved private deployment before uploading sensitive reports.

## Supported input formats
- CSV
- Excel: XLSX, XLS
- JSON (records or a list of records)
- XML (repeated row-like elements)

Different report templates may use different column names. The app suggests mappings; check them before analyzing. PDF and image-based reports are not supported in this MVP.

## Project structure
- `app.py`: Streamlit application and data normalization.
- `requirements.txt`: Python dependencies.
