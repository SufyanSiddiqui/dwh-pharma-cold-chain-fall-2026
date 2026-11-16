import sys, numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pharma_dwh.generator.schemas import DOMAINS
S=sys.argv[1]; src=S+"/source/"; land=S+"/landing/batch/"
csv={"master_data":"01_master_data.csv","pharmacy_sales":"05_pharmacy_sales_data.csv","hospital_demand":"06_hospital_demand_data.csv"}
hist={d:pd.read_csv(src+f,dtype=str,keep_default_na=False) for d,f in csv.items()}
ok=True
def chk(name,cond):
    global ok; ok&=bool(cond); print(("PASS " if cond else "FAIL ")+name)
data={}
for p in ["2026-01","2026-02"]:
    for d,(sheet,cols,num) in DOMAINS.items():
        x=pd.read_excel(f"{land}{sheet}_{p}.xlsx",sheet_name=None,dtype=object,keep_default_na=False)
        chk(f"{d} {p}: one sheet named {sheet}", list(x)==[sheet])
        df=x[sheet]; data[(d,p)]=df
        chk(f"{d} {p}: headers == CSV headers", list(df.columns)==list(hist[d].columns))
        bad=[c for c in num if not df[c].map(lambda v:isinstance(v,(int,float))).all()]
        chk(f"{d} {p}: numeric columns are numbers {bad}", not bad)
        txt=[c for c in cols if c not in num and not df[c].map(lambda v:isinstance(v,str)).all()]
        chk(f"{d} {p}: text columns are text {txt}", not txt)
s1,s2=data[("pharmacy_sales","2026-01")],data[("pharmacy_sales","2026-02")]
h=hist["pharmacy_sales"]; m=hist["master_data"]
for p,s in [("2026-01",s1),("2026-02",s2)]:
    chk(f"{p} sales: all dates in month", s.SalesDate.str[:7].eq(p).all())
    chk(f"{p} sales: timestamp date == SalesDate", s.SalesTimestampUTC.str[:10].eq(s.SalesDate).all())
    chk(f"{p} sales: sale after delivery date", (s.SalesDate>=s.PharmacyDeliveryDate).all())
    chk(f"{p} sales: expiry after sale", (s.BatchExpiryDate>s.SalesDate).all())
    chk(f"{p} sales: DaysToExpiry correct", ((pd.to_datetime(s.BatchExpiryDate)-pd.to_datetime(s.SalesDate)).dt.days==s.DaysToExpiryAtSale.astype(int)).all())
    for fk in ["PharmacyID","MedicineID","WarehouseLotID","ProductionBatchID","PharmacyDeliveryID","HospitalID"]:
        chk(f"{p} sales: {fk} exists in history", set(s[fk])<=set(h[fk]))
    # delivery rows are copied intact: every (delivery -> lot, batch, medicine, pharmacy) combo already exists in history
    combo=["PharmacyDeliveryID","WarehouseLotID","ProductionBatchID","MedicineID","PharmacyID","SourceWarehouseID","GTIN14","BatchExpiryDate"]
    hc=set(map(tuple,h[combo].drop_duplicates().values)); chk(f"{p} sales: lot/batch/medicine/pharmacy combos valid", set(map(tuple,s[combo].values))<=hc)
    f=lambda c:s[c].astype(float)
    chk(f"{p} sales: gross=q*price", np.isclose(f("GrossSalesAmountUSD"),f("QuantitySoldPacks")*f("UnitRetailPriceUSD"),atol=.011).all())
    chk(f"{p} sales: net=gross-disc", np.isclose(f("NetSalesAmountUSD"),f("GrossSalesAmountUSD")-f("DiscountAmountUSD"),atol=.011).all())
    chk(f"{p} sales: margin=net-cogs", np.isclose(f("GrossMarginUSD"),f("NetSalesAmountUSD")-f("CostOfGoodsSoldUSD"),atol=.011).all())
    chk(f"{p} sales: tax ~6% of net", ((f("SalesTaxUSD")/f("NetSalesAmountUSD")).between(.055,.065)).all())
    chk(f"{p} sales: hospital pharmacies never ecommerce", not ((s.PharmacyType=="Hospital Pharmacy")&(s.SalesChannel=="Ecommerce")).any())
    chk(f"{p} sales: HospitalID only for hospital pharmacies", ((s.HospitalID!="")==(s.PharmacyType=="Hospital Pharmacy")).all())
    chk(f"{p} sales: Rx id iff prescription flag", ((s.PrescriptionID!="")==(s.PrescriptionRequiredFlag=="Y")).all())
    chk(f"{p} sales: return fields consistent", ((s.ReturnFlag=="Y")==(s.ReturnedQuantityPacks.astype(int)==1)).all() and ((s.ReturnFlag=="Y")==(s.SaleStatus=="Partially returned")).all())
    chk(f"{p} sales: PayerType valid for pharmacy type", not ((s.PharmacyType!="Hospital Pharmacy")&(s.PayerType=="Hospital formulary")).any())
    chk(f"{p} sales: ids sorted in time order", s.SalesTransactionID.is_monotonic_increasing and s.SalesTimestampUTC.is_monotonic_increasing)
    chk(f"{p} sales: ids don't collide with history", not (set(s.SalesTransactionID)&set(h.SalesTransactionID)) and not (set(s.PrescriptionID)-{""})&set(h.PrescriptionID))
chk("sales ids unique across periods", not set(s1.SalesTransactionID)&set(s2.SalesTransactionID))
chk("rx ids unique across periods", not (set(s1.PrescriptionID)&set(s2.PrescriptionID))-{""})
# price changes carried into sales
ms=data[("master_data","2026-01")]
for _,r in ms.iterrows():
    old=m[m.MedicineID==r.MedicineID].iloc[0]
    rows=s1[s1.MedicineID==r.MedicineID]
    chk(f"master {r.MedicineID}: new price > old and used in sales", r.RecommendedRetailPriceUSD>float(old.RecommendedRetailPriceUSD) and (rows.UnitRetailPriceUSD.astype(float)==r.RecommendedRetailPriceUSD).all())
    chk(f"master {r.MedicineID}: only price/date columns differ", all(str(r[c])==str(old[c]) for c in m.columns if c not in("WholesalePriceUSD","RecommendedRetailPriceUSD","EffectiveFromDate")))
# hospital
hh=hist["hospital_demand"]
for p in ["2026-01","2026-02"]:
    d=data[("hospital_demand",p)]; n=lambda c:d[c].astype(float)
    chk(f"{p} hosp: 756 rows, 12x63", len(d)==756 and d.HospitalID.nunique()==12 and d.MedicineID.nunique()==63 and not d.duplicated(["HospitalID","MedicineID"]).any())
    chk(f"{p} hosp: month", (d.DemandMonth==p+"-01").all())
    chk(f"{p} hosp: closing identity (when no shortfall)", ((n("ClosingStockPacks")==n("OpeningStockPacks")+n("ReceivedQuantityPacks")-n("DispensedQuantityPacks")-n("WastageQuantityPacks"))|(n("UnfulfilledDemandPacks")>0)).all())
    chk(f"{p} hosp: no negatives", (d[[c for c in d.columns if c.endswith("Packs")]].astype(float)>=0).all().all())
    chk(f"{p} hosp: status matches unfulfilled", ((d.MedicationRequestStatus=="Partially fulfilled")==(n("UnfulfilledDemandPacks")>0)).all())
    chk(f"{p} hosp: dimension attrs unchanged vs history", d.merge(hh[["HospitalID","MedicineID","HospitalName","LicensedBeds","FormularyStatus"]].drop_duplicates(),on=["HospitalID","MedicineID"],suffixes=("","_h")).pipe(lambda x:(x.HospitalName==x.HospitalName_h).all() and (x.LicensedBeds.astype(str)==x.LicensedBeds_h).all()))
    chk(f"{p} hosp: ids not in history", not set(d.HospitalDemandRecordID)&set(hh.HospitalDemandRecordID))
chk("hosp ids unique across periods", not set(data[("hospital_demand","2026-01")].HospitalDemandRecordID)&set(data[("hospital_demand","2026-02")].HospitalDemandRecordID))
print("ALL PASS" if ok else "SOME FAILED")
