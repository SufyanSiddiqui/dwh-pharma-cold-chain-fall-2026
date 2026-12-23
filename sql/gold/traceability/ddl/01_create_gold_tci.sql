-- Phase 3 Traceability & Cold-Chain Integrity (TCI) tables in gold.duckdb.
-- Runs after the Phase 1 and 2 DDL: dim_date, dim_warehouse, dim_plant, dim_medicine are shared.
-- Key -1 is the "Unknown / Not applicable" member: zone -1 for shipment loggers, carrier -1 for zone loggers.

-- ---------------------------------------------------------------- dimensions (all SCD1)
CREATE TABLE IF NOT EXISTS gold.dim_time_of_day (
    TimeOfDayKey INTEGER PRIMARY KEY,      -- hour 0-23
    HourOfDay    SMALLINT,
    HourLabel    VARCHAR,
    DayPart      VARCHAR
);

CREATE TABLE IF NOT EXISTS gold.dim_storage_zone (
    StorageZoneKey     INTEGER PRIMARY KEY,
    StorageZoneID      VARCHAR UNIQUE,
    WarehouseKey       INTEGER,            -- outrigger to dim_warehouse
    ZoneType           VARCHAR,            -- Cold chain / Ambient
    StorageCondition   VARCHAR,            -- 2-8 C / 15-25 C
    ZoneMinTempC       DECIMAL(5,2),
    ZoneMaxTempC       DECIMAL(5,2),
    ZoneMaxHumidityPct DECIMAL(5,2),
    HasLogger          BOOLEAN,
    ZoneSource         VARCHAR             -- Warehouse + logger / Warehouse only / Logger only
);

CREATE TABLE IF NOT EXISTS gold.dim_device (
    DeviceKey  INTEGER PRIMARY KEY,
    DeviceID   VARCHAR UNIQUE,
    DeviceType VARCHAR,
    AssetType  VARCHAR                     -- Warehouse zone / Shipment
);

-- replaces dim_vehicle: the data has no vehicle, the carrier and its mode are the transport class
CREATE TABLE IF NOT EXISTS gold.dim_carrier (
    CarrierKey    INTEGER PRIMARY KEY,
    CarrierID     VARCHAR UNIQUE,
    CarrierName   VARCHAR,
    TransportMode VARCHAR
);

CREATE TABLE IF NOT EXISTS gold.junk_reading_status (
    ReadingStatusKey  INTEGER PRIMARY KEY,
    ReadingStatusHash VARCHAR UNIQUE,
    AlertSeverity     VARCHAR,
    ReadingQuality    VARCHAR,
    BreachType        VARCHAR,
    DoorOpenFlag      BOOLEAN,
    LateArrivalFlag   BOOLEAN
);

CREATE TABLE IF NOT EXISTS gold.junk_trace_status (
    TraceStatusKey  INTEGER PRIMARY KEY,
    TraceStatusHash VARCHAR UNIQUE,
    ExposureStatus  VARCHAR,               -- Monitored - clean / Monitored - excursion / Not monitored
    StorageClass    VARCHAR                -- Cold chain / Ambient
);

-- ---------------------------------------------------------------- facts
-- Transaction: one row per sensor reading
CREATE TABLE IF NOT EXISTS gold.fact_iot_reading (
    SensorReadingID       VARCHAR PRIMARY KEY,
    ReadingDateKey        INTEGER NOT NULL,
    TimeOfDayKey          INTEGER NOT NULL,
    DeviceKey             INTEGER NOT NULL,
    StorageZoneKey        INTEGER NOT NULL,
    WarehouseKey          INTEGER NOT NULL,
    CarrierKey            INTEGER NOT NULL,
    ReadingStatusKey      INTEGER NOT NULL,
    ShipmentID            VARCHAR,           -- degenerate
    SSCC18                VARCHAR,           -- degenerate
    EventTimestampUTC     TIMESTAMP NOT NULL,
    IngestionTimestampUTC TIMESTAMP,
    EventSequenceNumber   INTEGER,
    TemperatureC          DECIMAL(5,2),
    RelativeHumidityPct   DECIMAL(5,2),
    ShockG                DECIMAL(6,3),
    AllowedMinTempC       DECIMAL(5,2),
    AllowedMaxTempC       DECIMAL(5,2),
    AllowedMaxHumidityPct DECIMAL(5,2),
    TempDeviationC        DECIMAL(5,2),
    HumidityOverPct       DECIMAL(5,2),
    BatteryLevelPct       DECIMAL(5,1),
    SignalStrengthDbm     INTEGER,
    DataLatencySeconds    INTEGER,
    _loaded_at            TIMESTAMPTZ
);

-- Periodic snapshot: one row per logger and hour with at least one reading
CREATE TABLE IF NOT EXISTS gold.fact_thermal_exposure_hourly (
    ExposureDateKey        INTEGER NOT NULL,
    TimeOfDayKey           INTEGER NOT NULL,
    DeviceKey              INTEGER NOT NULL,
    StorageZoneKey         INTEGER NOT NULL,
    WarehouseKey           INTEGER NOT NULL,
    CarrierKey             INTEGER NOT NULL,
    ShipmentID             VARCHAR,
    ReadingCount           INTEGER,
    ValidReadingCount      INTEGER,
    BreachReadingCount     INTEGER,
    TempBreachCount        INTEGER,
    HumidityBreachCount    INTEGER,
    ShockEventCount        INTEGER,
    CriticalAlertCount     INTEGER,
    WarningAlertCount      INTEGER,
    LateReadingCount       INTEGER,
    ReadingIntervalMinutes INTEGER,          -- non-additive
    OutOfRangeMinutes      INTEGER,          -- estimate: breach readings x interval
    MinTempC               DECIMAL(5,2),
    AvgTempC               DECIMAL(5,2),
    MaxTempC               DECIMAL(5,2),
    MaxHumidityPct         DECIMAL(5,2),
    MaxTempDeviationC      DECIMAL(5,2),
    MaxShockG              DECIMAL(6,3),
    _loaded_at             TIMESTAMPTZ,
    PRIMARY KEY (ExposureDateKey, TimeOfDayKey, DeviceKey)
);

-- Accumulating snapshot: one row per warehouse lot, from dispatch to last sale
CREATE TABLE IF NOT EXISTS gold.fact_lot_trace (
    WarehouseLotID            VARCHAR PRIMARY KEY,
    ProductionBatchID         VARCHAR,       -- degenerate
    InboundShipmentID         VARCHAR,       -- degenerate
    InboundShipmentLineNumber INTEGER,       -- degenerate
    DispatchDateKey           INTEGER NOT NULL,
    DeliveryDateKey           INTEGER NOT NULL,
    LotReceiptDateKey         INTEGER NOT NULL,
    FirstSaleDateKey          INTEGER NOT NULL,
    LastSaleDateKey           INTEGER NOT NULL,
    ExpiryDateKey             INTEGER NOT NULL,
    MedicineKey               INTEGER NOT NULL,
    PlantKey                  INTEGER NOT NULL,
    CarrierKey                INTEGER NOT NULL,
    WarehouseKey              INTEGER NOT NULL,
    StorageZoneKey            INTEGER NOT NULL,
    TraceStatusKey            INTEGER NOT NULL,
    ReceivedPacks             INTEGER,
    SoldPacks                 INTEGER,
    PharmaciesServed          INTEGER,       -- non-additive (distinct)
    ZoneBreachReadings        INTEGER,
    ZoneOutOfRangeMinutes     INTEGER,
    TransitShockEvents        INTEGER,
    _loaded_at                TIMESTAMPTZ
);

-- ---------------------------------------------------------------- role-playing date views
-- dim_lot_receipt_date, dim_dispatch_date, dim_delivery_date and dim_expiry_date are reused.
CREATE OR REPLACE VIEW gold.dim_exposure_date AS
    SELECT DateKey AS ExposureDateKey, FullDate AS ExposureFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

CREATE OR REPLACE VIEW gold.dim_first_sale_date AS
    SELECT DateKey AS FirstSaleDateKey, FullDate AS FirstSaleFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;

CREATE OR REPLACE VIEW gold.dim_last_sale_date AS
    SELECT DateKey AS LastSaleDateKey, FullDate AS LastSaleFullDate, * EXCLUDE (DateKey, FullDate)
    FROM gold.dim_date;
