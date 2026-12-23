-- Phase 4 (fact constellation): one new fact and one junk dimension on top of the Phase 1-3 marts.
-- Phase 1 feeds the demand forecast (pharmacy sales trend) and the safety stock (hospital pressure),
-- Phase 2 the stock, outbound and lead time, Phase 3 the cold-chain exposure.
-- Every other table it joins (dim_date, dim_warehouse, dim_medicine and the 9 existing facts) is conformed and unchanged.

CREATE TABLE IF NOT EXISTS gold.main.junk_replenishment_action (
    ReplenishmentActionKey INTEGER PRIMARY KEY,
    Action                 VARCHAR NOT NULL,   -- Hold: cold-chain check / Write-off risk / Transfer in / Order / Excess / OK
    ActionPriority         INTEGER NOT NULL,   -- 1 = most urgent
    StockBand              VARCHAR NOT NULL,   -- Stockout / Below safety stock / Below reorder point / Healthy / Over 180 days / No demand
    UNIQUE (Action, StockBand)
);

CREATE TABLE IF NOT EXISTS gold.main.fact_inventory_position (
    SnapshotDateKey         INTEGER NOT NULL,
    WarehouseKey            INTEGER NOT NULL,
    MedicineKey             INTEGER NOT NULL,   -- SCD2 version valid on the snapshot date
    ReplenishmentActionKey  INTEGER NOT NULL,
    ClosingPacks            INTEGER NOT NULL,   -- semi-additive (not over time)
    AvailablePacks          INTEGER NOT NULL,
    ShippedPacks            INTEGER NOT NULL,   -- outbound on the day, additive
    ReceivedPacks           INTEGER NOT NULL,
    AvgDailyDemandPacks     DECIMAL(12,2) NOT NULL,  -- trailing 90 days of outbound, non-additive
    SalesTrendIndex         DECIMAL(6,3) NOT NULL,   -- Phase 1: medicine's pharmacy sales, last 30 days vs the 60 before, 0.8 to 1.25
    ForecastDailyDemandPacks DECIMAL(12,2) NOT NULL, -- AvgDailyDemandPacks x SalesTrendIndex
    HospitalUnfulfilledPacks INTEGER NOT NULL,       -- Phase 1: unfulfilled hospital demand for the medicine last month (medicine level)
    HospitalPressureFlag    INTEGER NOT NULL,        -- 1 when hospitals were short of the medicine last month: safety stock x 1.25
    DaysOfSupply            DECIMAL(10,1),           -- NULL when there is no demand
    LeadTimeDays            DECIMAL(8,1) NOT NULL,   -- nominal manufacturing lead time + average delay + average transit
    SafetyStockPacks        INTEGER NOT NULL,
    ReorderPointPacks       INTEGER NOT NULL,
    RecommendedOrderPacks   INTEGER NOT NULL,
    NearExpiryPacks         INTEGER NOT NULL,   -- 90 days or less to expiry
    ShortShelfLifePacks     INTEGER NOT NULL,   -- under the medicine's minimum remaining shelf life: cannot be shipped
    ColdChainExposedPacks   INTEGER NOT NULL,   -- packs of lots stored during an excursion (Phase 3)
    StockValueUSD           DECIMAL(14,2) NOT NULL,
    AtRiskValueUSD          DECIMAL(14,2) NOT NULL,  -- short-shelf-life or cold-chain-exposed packs x unit cost
    _loaded_at              TIMESTAMPTZ DEFAULT current_timestamp,
    PRIMARY KEY (SnapshotDateKey, WarehouseKey, MedicineKey)
);
