-- Q2 (base): Channel revenue split and gross margin (Retail vs Hospital vs E-commerce) per quarter.
SELECT
    d.YearQuarter,
    j.ChannelGroup,
    ROUND(SUM(f.NetSalesAmountUSD), 2) AS NetRevenueUSD,
    ROUND(SUM(f.GrossMarginUSD), 2)    AS GrossMarginUSD,
    ROUND(100.0 * SUM(f.GrossMarginUSD) / NULLIF(SUM(f.NetSalesAmountUSD), 0), 2) AS GrossMarginPct,
    ROUND(100.0 * SUM(f.NetSalesAmountUSD)
          / SUM(SUM(f.NetSalesAmountUSD)) OVER (PARTITION BY d.YearQuarter), 2) AS RevenueSharePct
FROM gold.fact_sales AS f
JOIN gold.dim_sales_date AS d ON d.SalesDateKey = f.SalesDateKey
JOIN gold.junk_sales_profile AS j ON j.SalesProfileKey = f.SalesProfileKey
GROUP BY d.YearQuarter, j.ChannelGroup
ORDER BY d.YearQuarter, j.ChannelGroup;
