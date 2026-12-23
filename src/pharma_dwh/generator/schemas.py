"""Column layouts of the generated source tables (Phase 1: 01/05/06, Phase 2: 02/03/04, Phase 3: 07).

These must match the headers of the historical CSVs exactly: the ingestion layer
validates incoming files against them. tests/generator checks this against the CSVs.
"""
from __future__ import annotations

SHEET_MASTER = "01_master_data"
SHEET_SALES = "05_pharmacy_sales_data"
SHEET_HOSPITAL = "06_hospital_demand_data"
SHEET_MANUFACTURING = "02_manufacturing_data"
SHEET_DELIVERY = "03_manufacturer_delivery_data"
SHEET_WAREHOUSE = "04_warehouse_data"
SHEET_IOT = "07_iot_streaming_data"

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

# Phase 2 rows are copied from the source CSVs, so every value is written as text exactly as in the CSV
MANUFACTURING_COLUMNS = [
    "ManufacturingOrderID", "ProductionBatchID", "MedicineID", "GTIN14", "PlantID", "OrderDate",
    "DemandSignalSource", "PlanningRunType", "ManufacturingPriority", "PlannedStartDate",
    "PlannedCompletionDate", "ActualStartDate", "ActualCompletionDate", "PlannedQuantityPacks",
    "ActualQuantityPacks", "RejectedQuantityPacks", "ReleasedQuantityPacks", "YieldPct", "BatchStatus",
    "QualityTestStatus", "QualitySampleDate", "BatchReleaseDate", "ExpiryDate", "StandardBatchSizePacks",
    "ManufacturingLeadTimeDays", "SetupHours", "RunHours", "DowntimeHours", "DelayDays", "DelayReason",
    "LaborCostUSD", "MaterialCostUSD", "OverheadCostUSD", "TotalManufacturingCostUSD",
    "CostPerReleasedPackUSD", "DeviationFlag", "DeviationCategory", "SourceSystem",
    "RecordCreatedTimestampUTC",
]
DELIVERY_COLUMNS = [
    "ShipmentID", "ShipmentLineNumber", "SSCC18", "ManufacturingOrderID", "ProductionBatchID", "MedicineID",
    "GTIN14", "OriginPlantID", "OriginPlantGLN", "OriginPlantName", "DestinationWarehouseID",
    "DestinationWarehouseGLN", "DestinationWarehouseName", "DestinationCity", "DestinationState",
    "DestinationCountryCode", "CarrierID", "CarrierName", "TransportMode", "ColdChainRequiredFlag",
    "DispatchDate", "PromisedDeliveryDate", "ActualDeliveryDate", "ShipmentStatus", "ShippedQuantityPacks",
    "ReceivedQuantityPacks", "DamagedQuantityPacks", "ShortQuantityPacks", "DistanceMiles", "TransitHours",
    "OnTimeDeliveryFlag", "InFullDeliveryFlag", "OTIFFlag", "FreightCostUSD", "FreightCostPerPackUSD",
    "SealNumber", "TemperatureMonitoringRequiredFlag", "TemperatureExcursionFlag", "ProofOfDeliveryFlag",
    "DeliveryExceptionReason", "EPCISEventType", "SourceSystem",
]
WAREHOUSE_COLUMNS = [
    "InventorySnapshotID", "SnapshotDate", "WarehouseLotID", "InboundShipmentID", "InboundShipmentLineNumber",
    "ProductionBatchID", "MedicineID", "GTIN14", "WarehouseID", "WarehouseGLN", "WarehouseName",
    "StorageZoneID", "StorageCondition", "BatchExpiryDate", "DaysToExpiry", "InventoryStatus",
    "OpeningQuantityPacks", "ReceivedQuantityPacks", "PutawayQuantityPacks", "QuarantineQuantityPacks",
    "AvailableQuantityPacks", "ReservedQuantityPacks", "PickedQuantityPacks", "ShippedQuantityPacks",
    "TransferInQuantityPacks", "TransferOutQuantityPacks", "DamagedQuantityPacks", "ExpiredQuantityPacks",
    "AdjustmentQuantityPacks", "ClosingQuantityPacks", "StockoutFlag", "NearExpiryFlag", "FEFOComplianceFlag",
    "CycleCountPerformedFlag", "CycleCountVariancePacks", "DockToStockHours", "OrderPickingAccuracyPct",
    "AllocatedBinCapacityPacks", "WarehouseTotalCapacityPacks", "WarehouseActivityStatus", "SourceSystem",
]

IOT_COLUMNS = [
    "SensorReadingID", "DeviceID", "DeviceType", "AssetType", "ShipmentID", "SSCC18", "WarehouseID", "StorageZoneID",
    "EventTimestampUTC", "IngestionTimestampUTC", "EventSequenceNumber", "TemperatureC", "RelativeHumidityPct",
    "Latitude", "Longitude", "DoorOpenFlag", "ShockG", "BatteryLevelPct", "SignalStrengthDbm", "StorageMinTempC",
    "StorageMaxTempC", "MaxHumidityPct", "TemperatureBreachFlag", "HumidityBreachFlag", "ThresholdBreachFlag",
    "AlertSeverity", "ReadingQuality", "DataLatencySeconds", "LateArrivalFlag", "SourceStream",
]

# (sheet name, columns, numeric columns) per domain; the domain is also the landing file prefix.
DOMAINS = {
    "master_data": (SHEET_MASTER, MASTER_COLUMNS, MASTER_NUMERIC),
    "pharmacy_sales": (SHEET_SALES, SALES_COLUMNS, SALES_NUMERIC),
    "hospital_demand": (SHEET_HOSPITAL, HOSPITAL_COLUMNS, HOSPITAL_NUMERIC),
    "manufacturing_batch": (SHEET_MANUFACTURING, MANUFACTURING_COLUMNS, set()),
    "shipment_line": (SHEET_DELIVERY, DELIVERY_COLUMNS, set()),
    "warehouse_inventory": (SHEET_WAREHOUSE, WAREHOUSE_COLUMNS, set()),
    "iot_reading": (SHEET_IOT, IOT_COLUMNS, set()),
}
