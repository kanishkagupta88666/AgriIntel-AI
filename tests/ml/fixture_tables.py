"""Hand-built INVENTED tables for feature and label tests. Not generated, never loaded by application code.

Story (origin 2023-12-31, a Sunday and a month end):
  D0000: sells one 100 USD unit every month Jan 2022 to Dec 2023, then 50 per month Jan to Mar 2024.
         Target 100 per month for every month to Jun 2024 (planned each 15 October for the following year).
         Trailing 3 months 300, trailing 12 months 1,200, same 3 months a year earlier 300.
         Next-3-month target 300; realized 150 -> miss, realized shortfall 150.
  D0001: sells 200 per month in 2023 only; no target for Feb 2024 -> label undefined.
  Stock at the 2023-12-31 snapshot (D0000): units aged 100, 200 and 400 days; one floor plan expiring 2024-02-15.
  CRM (D0000): O1 open at the origin in 'quote' (it is WON on 2024-02-01, after the origin: a leakage trap),
               O2 won 2023-07-01, O3 lost 2023-08-01, O4 created 2024-01-10 (after the origin).
  Service labor 1,000 on 2023-11-10 and 400 on 2023-02-01; parts 50 on 2023-12-05.
"""
import pandas as pd

T = pd.Timestamp


def tables():
    months = pd.date_range("2022-01-01", "2024-06-01", freq="MS")
    sales = []
    for m in months[:24]:
        sales.append(("D0000", m + pd.Timedelta(days=14), 100.0))
    for m in months[24:27]:
        sales.append(("D0000", m + pd.Timedelta(days=14), 50.0))
    for m in months[12:24]:
        sales.append(("D0001", m + pd.Timedelta(days=14), 200.0))
    planned = lambda m: T(f"{m.year - 1}-10-15")  # noqa: E731
    targets = [("D0000", "row_crop_tractor", m, 100.0, planned(m)) for m in months]
    targets += [("D0001", "row_crop_tractor", m, 150.0, planned(m)) for m in months if m != T("2024-02-01")]
    return {
        "dealer": pd.DataFrame({"dealer_id": ["D0000", "D0001"], "territory_id": ["T01", "T02"],
                                "size_band": ["small", "large"], "capacity_units": [10, 40],
                                "opened_on": [T("2000-01-01"), T("2010-06-01")]}),
        "dealer_brand": pd.DataFrame({"dealer_id": ["D0000", "D0000", "D0001"], "brand": ["A", "B", "A"]}),
        "retail_sale": pd.DataFrame(sales, columns=["dealer_id", "sale_date", "retail_usd"]),
        "sales_target": pd.DataFrame(targets, columns=["dealer_id", "product_family", "month", "target_retail_usd", "planned_on"]),
        "crm_opportunity": pd.DataFrame({
            "opportunity_id": ["O1", "O2", "O3", "O4"], "dealer_id": ["D0000"] * 4,
            "created_on": [T("2023-10-01"), T("2023-06-01"), T("2023-05-01"), T("2024-01-10")],
            "quoted_value_usd": [500.0, 300.0, 200.0, 999.0]}),
        "crm_stage_event": pd.DataFrame({
            "opportunity_id": ["O1", "O1", "O1", "O2", "O2", "O3", "O3", "O4"],
            "event_date": [T("2023-10-01"), T("2023-11-01"), T("2024-02-01"), T("2023-06-01"), T("2023-07-01"),
                           T("2023-05-01"), T("2023-08-01"), T("2024-01-10")],
            "stage": ["lead", "quote", "won", "lead", "won", "lead", "lost", "lead"],
            "sequence": [1, 2, 3, 1, 2, 1, 2, 1]}),
        "inventory_snapshot": pd.DataFrame({
            "snapshot_date": [T("2023-12-31")] * 3 + [T("2023-12-24")], "dealer_id": ["D0000"] * 4,
            "days_in_stock": [100, 200, 400, 93],
            "floorplan_expiry_on": [pd.NaT, T("2024-02-15"), pd.NaT, pd.NaT]}),
        "service_record": pd.DataFrame({"dealer_id": ["D0000", "D0000"], "service_date": [T("2023-11-10"), T("2023-02-01")],
                                        "labor_usd": [1000.0, 400.0]}),
        "parts_transaction": pd.DataFrame({"dealer_id": ["D0000"], "transaction_date": [T("2023-12-05")], "net_usd": [50.0]}),
    }
