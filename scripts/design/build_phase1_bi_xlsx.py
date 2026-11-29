"""Build SDI.Excel.BI.xlsx: our SDI.Excel.xlsx sheets + the filled BI.Dynamics sheet.

The six DWH sheets are copied unchanged from SDI.Excel.xlsx (the ReadMe sheet is dropped,
because the BI template does not have it). BI.Dynamics is copied from the instructor's
template and our answers go in column C. Images are added when the files exist:

  docs/diagrams/sdi_kpi_tree.png                  KPI tree (made by this script)
  bi/screenshots/powerbi/reference_*.png|jpg      similar dashboards from Google Images
  bi/screenshots/powerbi/hand_sketch.png|jpg      photo of the hand-drawn dashboard
  bi/powerbi/BI_SS/BI2-SS1..5.png, BI-SS1.png     Power BI pages after refresh 2, main page after refresh 1

Run: python3 scripts/design/build_phase1_bi_xlsx.py [path/to/DAWH.BI.Template.xlsx]
"""
import copy
import sys
from pathlib import Path

import openpyxl
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from PIL import Image as PILImage, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs/reference/DAWH.BI.Template.xlsx"
SHOTS = ROOT / "bi/screenshots/powerbi"
BI_SS = ROOT / "bi/powerbi/BI_SS"
KPI_TREE = ROOT / "docs/diagrams/sdi_kpi_tree.png"
OUT = ROOT / "SDI.Excel.BI.xlsx"

ANSWERS = {
    "C2": "Same as DWH: Chief Commercial Officer (CCO), Head of Supply Chain, Regional Sales Managers, "
          "Commercial Financial Analysts, Hospital Account Managers.\n"
          "Main dashboard user: the demand planning lead (Head of Supply Chain team).",
    "C6": "I want to analyze dips in sales and demand patterns across time and location.\n"
          "Dataset guide Problem 1: sales and demand come from physical pharmacies, hospital pharmacies, "
          "e-commerce and hospital systems with no unified view. The dashboard puts all four on one model, "
          "month, medicine and region.",
    "C10": "When and why are my sales and demand dipping?\n"
           "Sub-questions: Is revenue holding up this month? Is hospital demand being met? "
           "Which medicine, channel, region or hospital caused the dip?",
    "C14": "Similar dashboards (sales performance, demand planning / forecast vs actual):",
    "C18": "Common pattern in the examples: 3-5 KPI cards with change vs last period on top, a trend line "
           "of actual vs plan, a ranked bar chart, filters on one side. We kept that pattern and dropped "
           "pies, gauges and maps (they do not answer 'when' or 'why').",
    "C22": "Prompt given to AI (Claude): our Gold star schema (fact_sales, fact_hospital_demand, dim_date, "
           "dim_medicine, dim_pharmacy, dim_hospital, dim_location, junk_sales_profile), the business "
           "question 'When and why are my sales and demand dipping?', and guardrails: one page, about 4 KPIs, "
           "detail one click away, sorted bars instead of pies, neutral colours with red only for bad, "
           "never colour alone, show data freshness, Power BI Desktop on the DuckDB Gold file.\n"
           "Result: build spec docs/design/phase1_sdi_powerbi_spec.md and the generated project bi/powerbi/pbip.",
    "C25": "Facts: fact_sales (transaction grain) for revenue, margin, packs; fact_hospital_demand "
           "(hospital x medicine x month snapshot) for forecast, requested, received, consumed, unfulfilled.\n"
           "Dimensions: Date (Year > Quarter > Month), Medicine (class > medicine, cold-chain), Channel, "
           "Pharmacy, Hospital, Region (one shared slicer table for both facts).\n"
           "The two facts are not joined to each other (hospital consumption overlaps hospital-pharmacy sales).",
    "C29": "Net revenue (NetSalesAmountUSD), Gross margin % (GrossMarginUSD / NetSalesAmountUSD; "
           "CostOfGoodsSoldUSD = Net - Margin), Forecast accuracy %, Fulfilment %.\n"
           "Supporting: Packs sold (QuantitySoldPacks), Packs per day (3M), Unfulfilled packs.",
    "C32": "All cards show the latest month in the selected range vs the month before. Targets are our assumptions.\n"
           "1. Net revenue = SUM(NetSalesAmountUSD); USD; per sale. Issue if down > 5% vs previous month.\n"
           "2. Gross margin % = SUM(GrossMarginUSD) / SUM(NetSalesAmountUSD); %. Red if lower than last month.\n"
           "3. Forecast accuracy = 1 - SUM|forecast - consumed| / SUM(consumed); % per hospital x medicine x month. Target >= 90%.\n"
           "4. Fulfilment = SUM(received) / SUM(requested) packs; %. Target >= 95%.\n"
           "Refresh: one month per generator run; Power BI refreshed after the Gold DAG.",
    "C35": "",  # KPI tree image
    "C38": "Date: Year, Quarter, YearMonth (drill-down). Medicine: GenericName, TherapeuticClass, "
           "DiseaseCategory, ColdChainFlag (❄), price history (SCD2). Channel: ChannelGroup, CustomerSegment, "
           "PayerType. Pharmacy: PharmacyName, PharmacyType, Region. Hospital: HospitalName, Region.",
    "C41": "No new DWH columns were needed: all of these are DAX measures on columns already in Gold.\n"
           "New to the dashboard: Revenue change % vs last month, Fulfilment %, Forecast accuracy %, "
           "Packs per day (3M), Issue count. The pipeline was refreshed twice (data through Sep 2026, then Oct 2026) and the "
           "dashboard picked up each new month.",
    "C44": "Analytical (with an operational monthly check): it monitors the latest month and lets the "
           "user drill down to find the cause.",
    "C47": "Monitor (KPI cards) -> diagnose (Needs attention, Why did it change?) -> act (Underlying data rows).",
    "C50": "Monthly, after each data refresh (one generated month = one refresh). The check takes a few minutes; "
           "action (restock, pricing, channel follow-up) is taken in the same week.",
    "C53": "First: the 4 KPI cards (red + ▼ = problem). Action trigger: revenue down more than 5% for a "
           "medicine, or a hospital below 95% fulfilment. The '⚠ Show issues (n)' button lists exactly those.",
    "C56": "Takeaway titles that state the result (e.g. 'Hospitals consumed 101% of forecast...'), KPI labels "
           "with unit and comparison month, freshness line ('Data through ... Gold loaded ...'), tooltips with "
           "the definition, 'Unknown' kept visible, and the caveats listed in the report.",
    "C59": "Desktop (16:9, 1280 x 720), Power BI Desktop.",
    "C62": "Main view: 4 KPIs, monthly hospital forecast variance, revenue + margin by channel, fastest and slowest "
           "10 medicines.\nOne click away (hidden pages): Needs attention (tables of issues), Why did it change? "
           "(decomposition trees), Medicine detail (demand from all 4 sources, price history), Underlying data "
           "(transaction rows).",
    "C66": "1. See if revenue and demand dipped this month.\n2. Find which medicines / hospitals dipped.\n"
           "3. Find why (channel, region, class, medicine).\n4. See the rows behind it.\n"
           "5. Compare demand from all sources for one medicine.",
    "C69": "1 -> KPI cards with ▲/▼ vs last month + monthly forecast variance columns (red = more than 2,000 packs off forecast).\n"
           "2 -> '⚠ Show issues' page: two sorted tables (medicines with falling revenue, hospitals < 95%).\n"
           "3 -> revenue/margin by channel combo chart (drill channel > class > medicine) + decomposition trees.\n"
           "4 -> Underlying data tables (drill-through).\n5 -> Medicine detail line chart (retail, hospital "
           "pharmacy, e-commerce, hospital consumption).",
    "C72": "Month range (between): picks the period; the KPIs use its last month.\n"
           "Region: the 'location' part of the question; one slicer filters both facts.\n"
           "Channel (sales only): retail vs hospital vs e-commerce dips.\n"
           "Reset filters button returns to the default view. Kept to 3 so the page stays simple.",
    "C75": "",  # hand sketch image
    "C78": "Yes. 'When': KPI month + trend lines by month. 'Why': Needs attention -> Why did it change? -> "
           "Underlying data. Checked after each refresh: new month appears, KPIs and issue count change.",
    "C81": "Top-left to bottom-right: title + freshness, 4 KPI cards, the two main trend/channel charts, "
           "then the mover charts. Filters and action buttons sit in the left pane.",
    "C84": "Neutral grey/blue palette, one accent; red = bad, green = better, always with ▲/▼ text (never "
           "colour alone); ❄ marks cold-chain. White space between groups, KPI cards grouped in one row. "
           "Bars start at zero, sorted high to low; no pies or 3D. Takeaway titles; tooltips show "
           "unfulfilled packs, fulfilment % and change %. Targets labelled as assumptions.",
}


def make_kpi_tree():
    """Draw a simple KPI tree (boxes and lines) as a PNG."""
    w, h = 1400, 560
    img = PILImage.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("Arial.ttf", 22)
        bold = ImageFont.truetype("Arial Bold.ttf", 24)
    except OSError:
        font = bold = ImageFont.load_default()

    def box(cx, cy, text, top=False):
        bw, bh = (380, 70) if top else (300, 80)
        fill = "#1D2939" if top else "#F2F4F7"
        d.rounded_rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], 12,
                            fill=fill, outline="#5B7083", width=2)
        d.multiline_text((cx, cy), text, font=bold if top else font,
                         fill="white" if top else "#1D2939", anchor="mm", align="center")
        return cx, cy, bh

    def link(a, b):
        d.line([a[0], a[1] + a[2] / 2, b[0], b[1] - b[2] / 2], fill="#5B7083", width=2)

    root = box(700, 50, "Are sales and demand dipping?", top=True)
    sales = box(360, 180, "Sales health\n(fact_sales)")
    demand = box(1040, 180, "Demand met?\n(fact_hospital_demand)")
    link(root, sales)
    link(root, demand)
    leaves = [
        (sales, 190, 320, "Net revenue\n(▼ > 5% = issue)"),
        (sales, 530, 320, "Gross margin %\n= Margin / Net"),
        (demand, 870, 320, "Forecast accuracy\n(target 90%)"),
        (demand, 1210, 320, "Fulfilment %\n(target 95%)"),
    ]
    for parent, x, y, text in leaves:
        link(parent, box(x, y, text))
    bottom = [
        (190, 460, "Packs sold x price\n- discount"),
        (530, 460, "Net - COGS"),
        (870, 460, "Forecast vs\nconsumed packs"),
        (1210, 460, "Received / requested\n(unfulfilled packs)"),
    ]
    for x, y, text in bottom:
        link((x, 320, 80), box(x, y, text))
    KPI_TREE.parent.mkdir(parents=True, exist_ok=True)
    img.save(KPI_TREE)


def copy_sheet(src, dst):
    for row in src.iter_rows():
        for c in row:
            n = dst.cell(row=c.row, column=c.column, value=c.value)
            if c.has_style:
                n._style = copy.copy(c._style)
    for key, dim in src.column_dimensions.items():
        dst.column_dimensions[key].width = dim.width
    for key, dim in src.row_dimensions.items():
        dst.row_dimensions[key].height = dim.height


def main():
    make_kpi_tree()
    wb = openpyxl.load_workbook(ROOT / "SDI.Excel.xlsx")
    if "ReadMe" in wb.sheetnames:
        del wb["ReadMe"]

    template = openpyxl.load_workbook(TEMPLATE)["BI.Dynamics"]
    ws = wb.create_sheet("BI.Dynamics")
    copy_sheet(template, ws)

    for ref, text in ANSWERS.items():
        cell = ws[ref]
        cell.value = text
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for row in range(2, 85):
        ws.cell(row=row, column=2).alignment = Alignment(wrap_text=True, vertical="top")

    # each image group goes on the row under its question: first image in C, then D, E, ...
    images = {
        "C14": sorted(SHOTS.glob("reference_*.*")),
        "C35": [KPI_TREE],
        "C75": sorted(SHOTS.glob("hand_sketch.*")),
        "C78": sorted(BI_SS.glob("BI2-SS*.png")) + [BI_SS / "BI-SS1.png"],
    }
    for ref, paths in images.items():
        row = ws[ref].row + 1
        tallest = 0
        for i, path in enumerate(paths):
            col = get_column_letter(3 + i)
            ws.column_dimensions[col].width = max(ws.column_dimensions[col].width or 0, 80)
            img = Image(str(path))
            img.width, img.height = 560, int(img.height * 560 / img.width)
            ws.add_image(img, f"{col}{row}")
            tallest = max(tallest, img.height)
        if tallest:
            ws.row_dimensions[row].height = tallest * 0.75 + 6  # pixels to points

    wb.save(OUT)
    print("wrote", OUT)
    for ref, paths in images.items():
        print(f"  {ref}: {len(paths)} image(s)")


if __name__ == "__main__":
    main()
