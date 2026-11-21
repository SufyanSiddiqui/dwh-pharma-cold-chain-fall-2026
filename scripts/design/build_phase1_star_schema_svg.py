"""Generate the Phase 1 SDI constellation (star schema) diagram as SVG."""
import sys
from xml.sax.saxutils import escape

OUT = sys.argv[1]
W, H = 1700, 1140
LINE = 17.5          # line height for attribute rows
HEAD = 40            # title bar height

THEME = {
    "fact":     ("#1E3A8A", "#EEF2FF", "#C7D2FE"),
    "dim":      ("#166534", "#F0FDF4", "#BBF7D0"),
    "date":     ("#B45309", "#FFFBEB", "#FDE68A"),
    "junk":     ("#6B21A8", "#FAF5FF", "#E9D5FF"),
    "outrig":   ("#0F766E", "#F0FDFA", "#99F6E4"),
}
TAG = {  # tag -> (label, color)
    "PK": ("PK", "#B91C1C"), "FK": ("FK", "#1D4ED8"), "DD": ("DD", "#7C3AED"),
    "NK": ("NK", "#0F766E"), "A": ("Σ", "#15803D"), "S": ("~Σ", "#B45309"),
    "N": ("ø", "#64748B"), "S2": ("2", "#BE185D"), "": ("", "#000"),
}

parts = []
def add(s): parts.append(s)

def box(x, y, w, title, subtitle, rows, kind):
    dark, light, chip = THEME[kind]
    h = HEAD + 22 + len(rows) * LINE + 12
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{light}" stroke="{dark}" stroke-width="2" filter="url(#sh)"/>')
    add(f'<path d="M{x},{y+10} a10,10 0 0 1 10,-10 h{w-20} a10,10 0 0 1 10,10 v{HEAD-10} h-{w} z" fill="{dark}"/>')
    add(f'<text x="{x+w/2}" y="{y+26}" text-anchor="middle" font-size="15" font-weight="800" fill="#fff">{escape(title)}</text>')
    add(f'<text x="{x+w/2}" y="{y+HEAD+16}" text-anchor="middle" font-size="11.5" font-style="italic" fill="{dark}">{escape(subtitle)}</text>')
    ty = y + HEAD + 22
    for tag, name in rows:
        ty += LINE
        lab, col = TAG[tag]
        if tag == "--":
            continue
        if lab:
            add(f'<rect x="{x+10}" y="{ty-12.5}" width="24" height="15" rx="3" fill="#fff" stroke="{col}" stroke-width="1"/>')
            add(f'<text x="{x+22}" y="{ty-1.5}" text-anchor="middle" font-size="9.5" font-weight="700" fill="{col}">{lab}</text>')
        add(f'<text x="{x+42}" y="{ty}" font-size="12.5" fill="#0F172A">{escape(name)}</text>')
    return h

def path(d, cls="rel", label=None, lx=None, ly=None, anchor="middle"):
    add(f'<path class="{cls}" d="{d}"/>')
    if label:
        add(f'<text x="{lx}" y="{ly}" class="lbl" text-anchor="{anchor}">{escape(label)}</text>')

add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Inter, \'Segoe UI\', Helvetica, Arial, sans-serif">')
add('<title>Phase 1 SDI: Fact Constellation</title>')
add('''<defs>
<filter id="sh" x="-5%" y="-5%" width="110%" height="115%"><feDropShadow dx="0" dy="1.5" stdDeviation="2" flood-color="#0f172a" flood-opacity="0.13"/></filter>
<marker id="crow" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="10" markerHeight="10" orient="auto-start-reverse"><path d="M0,6 L11,6 M11,0 L0,6 L11,12" fill="none" stroke="#334155" stroke-width="1.4"/></marker>
<style>
.rel{stroke:#334155;stroke-width:1.8;fill:none;marker-start:url(#crow)}
.out{stroke:#0F766E;stroke-width:1.8;fill:none;stroke-dasharray:6 4;marker-start:url(#crow)}
.lbl{font-size:11px;font-style:italic;fill:#475569}
</style></defs>''')
add(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')
add('<text x="40" y="44" font-size="25" font-weight="800" fill="#0F172A">Phase 1: Sales &amp; Demand Intelligence (SDI) · Fact Constellation</text>')
add('<text x="40" y="68" font-size="13.5" fill="#475569">Two facts share conformed dimensions (Date, Medicine, Hospital, Pharmacy) → drill-across at month × medicine × hospital. Gold layer: gold.duckdb</text>')

# ---------------- top row ----------------
box(200, 95, 360, "junk_sales_profile", "Junk dimension · 4,198 combos after 2 refreshes", [
    ("PK", "SalesProfileKey"), ("", "ChannelGroup (Retail / Hospital / E-com)"),
    ("", "SalesChannel · PharmacyType"), ("", "CustomerSegment · PayerType"), ("", "PaymentMethod · PromotionCode"),
    ("", "PrescriptionRequiredFlag"), ("", "ReturnFlag · SaleStatus"), ("", "EcommerceDeliveryStatus"),
], "junk")
box(650, 95, 400, "dim_date", "Role-playing · 2023-01-01 → 2029-12-31", [
    ("PK", "DateKey (YYYYMMDD)"), ("NK", "FullDate"), ("", "Year › Quarter › YearMonth › Date"),
    ("", "MonthName · MonthStartDate · WeekOfYear"), ("", "DayOfMonth · DayName · IsWeekend"),
    ("", "Roles: Sales · Delivery · Expiry · DemandMonth"),
], "date")
box(1140, 95, 360, "junk_demand_status", "Junk dimension", [
    ("PK", "DemandStatusKey"), ("", "MedicationRequestStatus"), ("", "FormularyStatus"),
], "junk")

# ---------------- middle row ----------------
fs_y, fh_y = 360, 360
box(200, fs_y, 360, "fact_sales", "Transactional · 1 row = 1 sales transaction", [
    ("PK", "SalesTransactionID (degenerate)"),
    ("FK", "SalesDateKey · DeliveryDateKey · ExpiryDateKey"),
    ("FK", "MedicineKey (SCD2 version on SalesDate)"),
    ("FK", "PharmacyKey"), ("FK", "HospitalKey (−1 = not a hospital)"), ("FK", "SalesProfileKey"),
    ("DD", "PharmacyOrderID · PharmacyDeliveryID"), ("DD", "WarehouseLotID · ProductionBatchID"),
    ("A", "QuantitySoldPacks"), ("A", "GrossSalesAmountUSD"), ("A", "DiscountAmountUSD"),
    ("A", "NetSalesAmountUSD  (= revenue)"), ("A", "SalesTaxUSD"), ("A", "CostOfGoodsSoldUSD"),
    ("A", "GrossMarginUSD  (= Net − COGS)"), ("A", "ReturnedQuantityPacks"),
    ("N", "UnitRetailPriceUSD"), ("N", "DaysToExpiryAtSale"),
], "fact")
box(1140, fh_y, 360, "fact_hospital_demand", "Periodic snapshot · hospital × medicine × month", [
    ("PK", "DemandMonthKey + HospitalKey + MedicineKey"),
    ("FK", "PharmacyKey (hospital pharmacy)"), ("FK", "DemandStatusKey"),
    ("DD", "HospitalDemandRecordID"),
    ("A", "Forecast · Requested · Approved Packs"), ("A", "ReceivedQuantityPacks"),
    ("A", "EmergencyRequestQuantityPacks"), ("A", "Dispensed · Consumed Packs"),
    ("A", "WastageQuantityPacks"), ("A", "UnfulfilledDemandPacks"), ("A", "StockoutDays"),
    ("A", "EstimatedDiseaseCases · Admissions"), ("A", "OutpatientEncounters"),
    ("S", "OpeningStockPacks · ClosingStockPacks"),
    ("N", "ServiceLevelPct"), ("N", "AverageLeadTimeDays"), ("N", "DemandTrendIndex"),
], "fact")

box(650, 400, 400, "dim_hospital", "Conformed · SCD2", [
    ("PK", "HospitalKey"), ("NK", "HospitalID · HospitalPharmacyID"),
    ("", "HospitalName · HospitalType · HospitalGLN"),
    ("S2", "LicensedBeds · ICUBeds"), ("S2", "AverageOccupancyRatePct"),
    ("", "TraumaLevel · CatchmentPopulation"), ("FK", "LocationKey"),
    ("", "EffectiveFrom · EffectiveTo · IsCurrent"),
], "dim")
box(650, 640, 400, "dim_pharmacy", "Conformed · SCD1", [
    ("PK", "PharmacyKey"), ("NK", "PharmacyID"),
    ("", "PharmacyName · PharmacyGLN"), ("", "PharmacyType (Chain / Independent / Hospital)"),
    ("FK", "LocationKey"),
], "dim")

# ---------------- bottom row ----------------
box(200, 860, 420, "dim_medicine", "Conformed · SCD2 on prices & status", [
    ("PK", "MedicineKey"), ("NK", "MedicineID"),
    ("", "DiseaseCategory › TherapeuticClass › GenericName"),
    ("", "FictionalBrandName · GTIN14 · ICD10Category · ATCCode"),
    ("", "DosageForm · Strength · Route · PackSize"),
    ("", "PrescriptionClass · ControlledFlag · ColdChainFlag"),
    ("S2", "UnitMfgCost · WholesalePrice · RetailPrice · ProductStatus"),
    ("", "EffectiveFrom · EffectiveTo · IsCurrent"),
], "dim")
box(700, 860, 300, "dim_location", "Outrigger · 18 cities (+ unknown member)", [
    ("PK", "LocationKey"), ("NK", "City + State"),
    ("", "Country › Region › State › City"),
    ("", "Region = US Census region"),
], "outrig")

# ---------------- relationships (crow's foot = many side at the fact) ----------------
# junk_sales_profile -> fact_sales
path("M380,360 V309", label="SalesProfileKey", lx=388, ly=330, anchor="start")
# dim_date -> fact_sales (3 roles)
path("M520,360 V335 H700 V275", label="Sales · Delivery · Expiry roles", lx=610, ly=328)
# dim_date -> fact_hospital_demand
path("M1180,360 V335 H1000 V275", label="DemandMonth role", lx=1090, ly=328)
# junk_demand_status -> fact_hospital_demand
path("M1320,360 V222", label="DemandStatusKey", lx=1328, ly=330, anchor="start")
# Hospital <-> facts
path("M560,470 H650", label="HospitalKey", lx=605, ly=462)
path("M1140,470 H1050", label="HospitalKey", lx=1095, ly=462)
# Pharmacy <-> facts
path("M560,690 H650", label="PharmacyKey", lx=605, ly=682)
path("M1140,690 H1050", label="PharmacyKey", lx=1095, ly=682)
# Medicine <-> facts
path("M380,749 V860", cls="rel")
add('<text x="388" y="820" class="lbl">MedicineKey</text>')
path("M1170,732 V1112 H410 V1075", label="MedicineKey", lx=800, ly=1106)
# Outrigger: Location -> Pharmacy / Hospital
path("M850,802 V860", cls="out")
path("M1050,600 H1090 V920 H1000", cls="out", label="LocationKey", lx=1096, ly=760, anchor="start")
add('<text x="858" y="836" class="lbl" fill="#0F766E">LocationKey</text>')

# ---------------- legend ----------------
lx, ly = 1200, 905
add(f'<rect x="{lx}" y="{ly}" width="460" height="190" rx="10" fill="#F8FAFC" stroke="#CBD5E1"/>')
add(f'<text x="{lx+16}" y="{ly+26}" font-size="13" font-weight="700" fill="#0F172A">Legend</text>')
items = [("PK", "primary key"), ("FK", "foreign key"), ("DD", "degenerate dim"), ("NK", "natural key"),
         ("A", "fully additive"), ("S", "semi-additive (not over time)"), ("N", "non-additive"), ("S2", "SCD Type 2 attribute")]
for i, (t, txt) in enumerate(items):
    cx = lx + 16 + (i % 2) * 215
    cy = ly + 52 + (i // 2) * 24
    lab, col = TAG[t]
    add(f'<rect x="{cx}" y="{cy-12.5}" width="24" height="15" rx="3" fill="#fff" stroke="{col}"/>')
    add(f'<text x="{cx+12}" y="{cy-1.5}" text-anchor="middle" font-size="9.5" font-weight="700" fill="{col}">{lab}</text>')
    add(f'<text x="{cx+32}" y="{cy}" font-size="12" fill="#334155">{txt}</text>')
sw = [("fact", "Fact"), ("dim", "Conformed"), ("date", "Role-play"), ("junk", "Junk"), ("outrig", "Outrigger")]
for i, (k, txt) in enumerate(sw):
    cx = lx + 16 + i * 88
    add(f'<rect x="{cx}" y="{ly+152}" width="14" height="14" rx="3" fill="{THEME[k][0]}"/>')
    add(f'<text x="{cx+20}" y="{ly+164}" font-size="11.5" fill="#334155">{txt}</text>')
add(f'<path class="out" d="M{lx+16},{ly+180} H{lx+60}" style="marker-start:none"/><text x="{lx+68}" y="{ly+184}" font-size="11.5" fill="#334155">outrigger link</text>')
add(f'<path class="rel" d="M{lx+200},{ly+180} H{lx+250}"/><text x="{lx+258}" y="{ly+184}" font-size="11.5" fill="#334155">many side = fact</text>')

add('</svg>')
open(OUT, "w").write("\n".join(parts))
print("wrote", OUT)
