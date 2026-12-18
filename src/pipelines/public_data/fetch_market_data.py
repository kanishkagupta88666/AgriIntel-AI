"""Fetch real public market indicators and normalize to the market_observation contract.

Sources (all public, national US scope):
  FRED FEDFUNDS, ERS Feed Grains (corn), ERS Oil Crops (soybeans),
  NASS Agricultural Prices latest release (cross-check/vintage), ERS Farm Income,
  US Drought Monitor (CONUS), AEM US Ag Tractor & Combine flash report (latest month only).

Usage: .venv/bin/python -m pipelines.public_data.fetch_market_data
Outputs: data/bronze/public/* (raw), data/silver/public/market_observation.csv,
         data/manifests/public_data_sources.csv
A source that fails is recorded with status=failed; no values are substituted.
"""
import csv
import io
import re
import zipfile
from datetime import date

from pypdf import PdfReader

from .common import BRONZE, SILVER, fetch, rel, utc_now, write_manifest

START, END = "2022-01-01", "2026-10-31"
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

SOURCES = {
    "fred_fedfunds": dict(
        title="Federal Funds Effective Rate (FEDFUNDS), monthly",
        publisher="Board of Governors of the Federal Reserve System via FRED, Federal Reserve Bank of St. Louis",
        url="https://fred.stlouisfed.org/graph/fredgraph.csv?id=FEDFUNDS",
        file="fred_fedfunds.csv",
        license_notes="Public domain (Federal Reserve data); cite FRED. Revised series, no vintage history.",
    ),
    "ers_feed_grains": dict(
        title="Feed Grains Database: Yearbook Tables (Table 9, corn prices received by farmers)",
        publisher="USDA Economic Research Service (compiled from USDA NASS)",
        url="https://www.ers.usda.gov/media/5766/feed-grains-yearbook-tables-all-years.csv?v=96008",
        file="ers_feed_grains_yearbook.csv",
        license_notes="US federal government work, public domain; cite USDA ERS.",
    ),
    "ers_oil_crops": dict(
        title="Oil Crops Yearbook (Table 34, soybean prices received by U.S. farmers)",
        publisher="USDA Economic Research Service (compiled from USDA NASS)",
        url="https://www.ers.usda.gov/media/5218/all-tables-oil-crops-yearbook.csv?v=75515",
        file="ers_oil_crops_yearbook.csv",
        license_notes="US federal government work, public domain; cite USDA ERS.",
    ),
    "nass_agpr_1026": dict(
        title="Agricultural Prices, released October 30, 2026 (prices received by month, corn and soybeans)",
        publisher="USDA National Agricultural Statistics Service",
        url="https://usda.library.cornell.edu/sites/default/release-files/796128/agpr1026.zip",
        file="nass_agpr1026.zip",
        publication_date="2026-10-30",
        license_notes="US federal government work, public domain; cite USDA NASS. Latest month is preliminary.",
    ),
    "ers_farm_income": dict(
        title="Farm Income and Wealth Statistics, September 3, 2026 release (U.S. level)",
        publisher="USDA Economic Research Service",
        url="https://www.ers.usda.gov/media/29517/september-3-2026-release.zip",
        file="ers_farm_income_2026-09-03.zip",
        publication_date="2026-09-03",
        license_notes="US federal government work, public domain; 2026 values are forecasts.",
    ),
    "usdm_conus": dict(
        title="U.S. Drought Monitor, CONUS and total-US percent area by drought category (cumulative), weekly",
        publisher="National Drought Mitigation Center (UNL), USDA, NOAA",
        url=("https://usdmdataservices.unl.edu/api/USStatistics/GetDroughtSeverityStatisticsByAreaPercent"
             "?aoi=us&startdate=1/1/2022&enddate=10/31/2026&statisticsType=1"),
        file="usdm_conus_percent_area.csv",
        license_notes="Public; credit 'U.S. Drought Monitor, NDMC/USDA/NOAA'.",
    ),
    "aem_flash_2026_10": dict(
        title="AEM United States Ag Tractor and Combine Report, October 2026 (flash release)",
        publisher="Association of Equipment Manufacturers (AEM)",
        url=("https://www.aem.org/getattachment/261c39e3-982c-4da8-af96-5a7e90e2b952/"
             "October-2026-Farm_Flash_Trade_Press_With_Chart_PreRelease-Unitied-States.pdf"),
        file="aem_us_flash_2026-10.pdf",
        publication_date="2026-11-10",
        license_notes=("Copyright AEM, all rights reserved; public trade-press flash; reference with AEM "
                       "attribution. Raw PDF not committed. Monthly history requires paid AEM subscription."),
    ),
}


def obs(source_id, series_id, start, end, value, unit, url, available_on="", vintage="", geo="US"):
    return dict(source_id=source_id, series_id=series_id, geography_type="nation",
                geography_id=geo, period_start=start, period_end=end, available_on=available_on,
                value=value, unit=unit, vintage_id=vintage, source_url=url, source_kind="public")


def month_bounds(y: int, m: int) -> tuple[str, str]:
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return date(y, m, 1).isoformat(), date.fromordinal(nxt.toordinal() - 1).isoformat()


def in_range(start: str) -> bool:
    return START <= start <= END


def parse_fred(path, url):
    out = []
    for r in csv.DictReader(path.open()):
        d = r.get("observation_date") or r.get("DATE")
        if d and in_range(d) and r["FEDFUNDS"] not in ("", "."):
            y, m = int(d[:4]), int(d[5:7])
            out.append(obs("fred_fedfunds", "FEDFUNDS", *month_bounds(y, m), r["FEDFUNDS"], "percent", url))
    return out


def parse_ers_corn(path, url):
    out = []
    for r in csv.DictReader(path.open()):
        if (r["commodity"] == "Corn" and r["attribute"] == "Price received by farmers"
                and r["frequency"] == "Monthly" and r["geography"] == "United States"):
            m = MONTHS.get(r["timeperiod"][:3].lower())
            if m:
                s, e = month_bounds(int(r["year"]), m)
                if in_range(s):
                    out.append(obs("ers_feed_grains", "corn_price_received", s, e,
                                   r["amount"], "USD per bushel", url))
    return out


def parse_ers_soy(path, url):
    out = []
    for r in csv.DictReader(path.open(encoding="utf-8-sig")):
        if (r["Table_number"] == "34" and r["Commodity_Desc"] == "Soybeans"
                and r["Attribute_Desc"] == "Received by U.S. farmers"):
            m = MONTHS.get(r["Timeperiod_Desc"][:3].lower())
            if m and r["Marketing_Year"][:4].isdigit():
                s, e = month_bounds(int(r["Marketing_Year"][:4]), m)
                if in_range(s):
                    out.append(obs("ers_oil_crops", "soybean_price_received", s, e,
                                   r["Amount"], "USD per bushel", url))
    return out


def parse_nass_agpr(path, url):
    """Table 596 (monthly prices received, 3 calendar years). Vintage = release date."""
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith("_t596.csv"))
        rows = list(csv.reader(io.TextIOWrapper(z.open(name), encoding="latin1")))
    years = next(r for r in rows if r[1] == "h" and len(r) > 3 and r[3].isdigit())[3:]
    crops = next(r for r in rows if r[1] == "h" and "Corn" in r)[3:]
    out = []
    for r in rows:
        if r[1] != "d" or r[2][:3].lower() not in MONTHS:
            continue
        m = MONTHS[r[2][:3].lower()]
        for crop, yr, val in zip(crops, years, r[3:]):
            if crop in ("Corn", "Soybeans") and val.strip():
                s, e = month_bounds(int(yr), m)
                sid = "corn_price_received" if crop == "Corn" else "soybean_price_received"
                if in_range(s):
                    out.append(obs("nass_agpr_1026", sid, s, e, val, "USD per bushel", url,
                                   available_on="2026-10-30", vintage="agpr_2026-10-30"))
    return out


FARM_INCOME_KEYS = {"FIAUSNTFI--P": "net_farm_income", "CRAUSAC--VAP": "cash_receipts_all_commodities"}


def parse_farm_income(path, url):
    out = []
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        for r in csv.DictReader(io.TextIOWrapper(z.open(name), encoding="latin1")):
            if r["State"] == "US" and r["artificialKey"] in FARM_INCOME_KEYS and "2022" <= r["Year"] <= "2026":
                y = int(r["Year"])
                note = "forecast" if y == 2026 else "estimate"
                out.append(obs("ers_farm_income", FARM_INCOME_KEYS[r["artificialKey"]],
                               f"{y}-01-01", f"{y}-12-31", r["Amount"], f"thousand USD ({note})", url,
                               available_on="2026-09-03", vintage="ers_fiws_2026-09-03"))
    return out


# API returns CONUS and "Total" (all US areas incl. AK, HI, PR); keep both, labeled.
USDM_AREAS = {"CONUS": "CONUS", "Total": "US_total"}


def parse_usdm(path, url):
    out = []
    for r in csv.DictReader(path.open(encoding="utf-8-sig")):
        if in_range(r["ValidStart"]):
            for cat in ("D0", "D1", "D2", "D3", "D4"):
                out.append(obs("usdm_conus", f"pct_area_{cat}_or_worse", r["ValidStart"], r["ValidEnd"],
                               r[cat], "percent of area", url, geo=USDM_AREAS[r["AreaOfInterest"]]))
    return out


AEM_ROWS = ["< 40 HP", "40 < 100 HP", "100+ HP", "Total 2WD Farm Tractors",
            "4WD Farm Tractors", "Total Farm Tractors", "Self-Prop Combines"]


def parse_aem(path, url):
    """Flash PDF: per row -> month 2026, month 2025, %chg, YTD 2026, YTD 2025, %chg, beginning inventory."""
    lines = [l.strip() for l in PdfReader(str(path)).pages[0].extract_text().splitlines()]
    if "October" not in lines[1] or lines[2] != "2026":
        raise ValueError("unexpected AEM report header; refusing to parse")
    out = []
    for label in AEM_ROWS:
        i = lines.index(label)
        vals = [v.replace(",", "") for v in lines[i + 1:i + 8]]
        if not all(re.fullmatch(r"-?[\d.]+", v) for v in vals):
            raise ValueError(f"unexpected AEM values for {label}: {vals}")
        sid = "aem_" + re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
        avail, vint = "2026-11-10", "aem_flash_2026-10"
        out += [
            obs("aem_flash_2026_10", sid + "_retail_units", "2026-10-01", "2026-10-31", vals[0], "units", url, avail, vint),
            obs("aem_flash_2026_10", sid + "_retail_units", "2025-10-01", "2025-10-31", vals[1], "units", url, avail, vint),
            obs("aem_flash_2026_10", sid + "_retail_units_ytd", "2026-01-01", "2026-10-31", vals[3], "units", url, avail, vint),
            obs("aem_flash_2026_10", sid + "_retail_units_ytd", "2025-01-01", "2025-10-31", vals[4], "units", url, avail, vint),
            obs("aem_flash_2026_10", sid + "_beginning_inventory", "2026-10-01", "2026-10-01", vals[6], "units", url, avail, vint),
        ]
    return out


PARSERS = {
    "fred_fedfunds": parse_fred, "ers_feed_grains": parse_ers_corn, "ers_oil_crops": parse_ers_soy,
    "nass_agpr_1026": parse_nass_agpr, "ers_farm_income": parse_farm_income,
    "usdm_conus": parse_usdm, "aem_flash_2026_10": parse_aem,
}

UNAVAILABLE = [
    dict(source_id="nass_quickstats_api", kind="market_data", title="NASS Quick Stats API",
         publisher="USDA NASS", url="https://quickstats.nass.usda.gov/api", status="not_attempted_no_key",
         notes="Requires NASS API key (HTTP 401 without key); none configured. ERS yearbooks used instead."),
    dict(source_id="aem_monthly_history", kind="market_data",
         title="AEM US Ag Tractor & Combine monthly reports, Jan 2022-Sep 2026",
         publisher="Association of Equipment Manufacturers",
         url="https://www.aem.org/market-share-statistics/us-ag-tractor-and-combine-reports",
         status="unavailable_paywalled",
         notes="Only the latest flash report is publicly linked; history is a paid subscription. No values filled."),
]


def main():
    obs_rows, manifest = [], []
    for sid, s in SOURCES.items():
        dest = BRONZE / s["file"]
        row = dict(source_id=sid, kind="market_data", title=s["title"], publisher=s["publisher"],
                   url=s["url"], publication_date=s.get("publication_date", ""), retrieved_utc=utc_now(),
                   geography="CONUS and US total" if sid == "usdm_conus" else "United States (national)",
                   local_path=rel(dest), license_notes=s["license_notes"], commit_raw="no")
        try:
            row["bytes"], row["sha256"] = fetch(s["url"], dest, timeout=120)
            rows = PARSERS[sid](dest, s["url"])
            if not rows:
                raise ValueError("parsed zero observations")
            starts = sorted(r["period_start"] for r in rows)
            row.update(status="ok", record_count=len(rows), coverage_start=starts[0],
                       coverage_end=max(r["period_end"] for r in rows),
                       unit=";".join(sorted({r["unit"] for r in rows})),
                       notes=";".join(sorted({r["series_id"] for r in rows})))
            obs_rows += rows
        except Exception as e:  # record failure, never substitute values
            row.update(status="failed", record_count=0, notes=f"{type(e).__name__}: {e}"[:300])
        manifest.append(row)
        print(f"{sid:20s} {row['status']:7s} {row.get('record_count', 0):>5} "
              f"{row.get('coverage_start', '')}..{row.get('coverage_end', '')}")
    for u in UNAVAILABLE:
        manifest.append(dict(u, retrieved_utc=utc_now(), record_count=0, geography="United States (national)"))

    SILVER.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(obs_rows):
        r["observation_id"] = f"pub_{i:06d}"
    fields = ["observation_id", "source_id", "series_id", "geography_type", "geography_id", "period_start",
              "period_end", "available_on", "value", "unit", "vintage_id", "source_url", "source_kind"]
    with (SILVER / "market_observation.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(obs_rows)
    print(f"observations: {len(obs_rows)} -> {rel(SILVER / 'market_observation.csv')}")
    print("manifest:", rel(write_manifest("public_data_sources.csv", manifest)))


if __name__ == "__main__":
    main()
