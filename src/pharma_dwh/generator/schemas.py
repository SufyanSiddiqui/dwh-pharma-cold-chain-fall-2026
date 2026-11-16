"""Column layouts of the three Phase 1 source tables.

These must match the headers of the historical CSVs exactly: the ingestion layer
validates incoming files against them. tests/generator checks this against the CSVs.
"""
from __future__ import annotations

SHEET_MASTER = "01_master_data"
SHEET_SALES = "05_pharmacy_sales_data"
SHEET_HOSPITAL = "06_hospital_demand_data"

MASTER_COLUMNS = [
    "MedicineID", "InternalSKU", "GTIN14", "GenericName", "FictionalBrandName", "DiseaseCategory",
    "ICD10Category", "ATCCode", "TherapeuticClass", "DosageForm", "Strength", "RouteOfAdministration",
    "PackSize", "BaseUnitOfMeasure", "PrescriptionClass", "ControlledMedicineFlag", "ColdChainFlag",
    "StorageMinTempC", "StorageMaxTempC", "MaxHumidityPct", "ShelfLifeMonths",
    "MinimumRemainingShelfLifeDays", "PrimarySupplierID", "PrimaryPlantID", "ManufacturingLeadTimeDays",
    "StandardBatchSizePacks", "SafetyStockDays", "ReorderReviewCycleDays", "UnitManufacturingCostUSD",
    "WholesalePriceUSD", "RecommendedRetailPriceUSD", "ProductStatus", "EffectiveFromDate", "SourceSystem",
]
MASTER_NUMERIC = {
    "PackSize", "StorageMinTempC", "StorageMaxTempC", "MaxHumidityPct", "ShelfLifeMonths",
    "MinimumRemainingShelfLifeDays", "ManufacturingLeadTimeDays", "StandardBatchSizePacks",
    "SafetyStockDays", "ReorderReviewCycleDays", "UnitManufacturingCostUSD", "WholesalePriceUSD",
    "RecommendedRetailPriceUSD",
}

SALES_COLUMNS = [
    "SalesTransactionID", "SalesDate", "SalesTimestampUTC", "SalesChannel", "PharmacyID", "PharmacyGLN",
    "PharmacyName", "PharmacyType", "HospitalID", "PharmacyCity", "PharmacyState", "CountryCode",
    "PharmacyOrderID", "PharmacyDeliveryID", "PharmacyDeliveryDate", "DeliveryQuantityPacks",
    "DeliveryOTIFFlag", "WarehouseLotID", "SourceWarehouseID", "ProductionBatchID", "MedicineID", "GTIN14",
    "DiseaseCategory", "GenericName", "BatchExpiryDate", "DaysToExpiryAtSale", "QuantitySoldPacks",
    "UnitRetailPriceUSD", "GrossSalesAmountUSD", "DiscountAmountUSD", "NetSalesAmountUSD", "SalesTaxUSD",
    "CostOfGoodsSoldUSD", "GrossMarginUSD", "PromotionCode", "PrescriptionRequiredFlag", "PrescriptionID",
    "CustomerSegment", "PayerType", "PaymentMethod", "EcommerceDeliveryStatus", "ReturnFlag",
    "ReturnedQuantityPacks", "SaleStatus", "SourceSystem",
]
SALES_NUMERIC = {
    "DeliveryQuantityPacks", "DaysToExpiryAtSale", "QuantitySoldPacks", "UnitRetailPriceUSD",
    "GrossSalesAmountUSD", "DiscountAmountUSD", "NetSalesAmountUSD", "SalesTaxUSD", "CostOfGoodsSoldUSD",
    "GrossMarginUSD", "ReturnedQuantityPacks",
}

HOSPITAL_COLUMNS = [
    "HospitalDemandRecordID", "DemandMonth", "HospitalID", "HospitalGLN", "HospitalName", "HospitalType",
    "HospitalPharmacyID", "City", "State", "CountryCode", "LicensedBeds", "ICUBeds",
    "AverageOccupancyRatePct", "TraumaLevel", "CatchmentPopulation", "MedicineID", "GTIN14", "GenericName",
    "DiseaseCategory", "ICD10Category", "EstimatedDiseaseCases", "DiseaseRelatedAdmissions",
    "OutpatientEncounters", "ForecastDemandPacks", "RequestedQuantityPacks", "ApprovedQuantityPacks",
    "ReceivedQuantityPacks", "EmergencyRequestQuantityPacks", "OpeningStockPacks", "DispensedQuantityPacks",
    "ConsumedQuantityPacks", "WastageQuantityPacks", "ClosingStockPacks", "UnfulfilledDemandPacks",
    "StockoutDays", "ServiceLevelPct", "MedicationRequestStatus", "FormularyStatus", "AverageLeadTimeDays",
    "DemandTrendIndex", "SourceSystem",
]
HOSPITAL_NUMERIC = {
    "LicensedBeds", "ICUBeds", "AverageOccupancyRatePct", "CatchmentPopulation", "EstimatedDiseaseCases",
    "DiseaseRelatedAdmissions", "OutpatientEncounters", "ForecastDemandPacks", "RequestedQuantityPacks",
    "ApprovedQuantityPacks", "ReceivedQuantityPacks", "EmergencyRequestQuantityPacks", "OpeningStockPacks",
    "DispensedQuantityPacks", "ConsumedQuantityPacks", "WastageQuantityPacks", "ClosingStockPacks",
    "UnfulfilledDemandPacks", "StockoutDays", "ServiceLevelPct", "AverageLeadTimeDays", "DemandTrendIndex",
}

# (sheet name, columns, numeric columns) per domain; the domain is also the landing file prefix.
DOMAINS = {
    "master_data": (SHEET_MASTER, MASTER_COLUMNS, MASTER_NUMERIC),
    "pharmacy_sales": (SHEET_SALES, SALES_COLUMNS, SALES_NUMERIC),
    "hospital_demand": (SHEET_HOSPITAL, HOSPITAL_COLUMNS, HOSPITAL_NUMERIC),
}
