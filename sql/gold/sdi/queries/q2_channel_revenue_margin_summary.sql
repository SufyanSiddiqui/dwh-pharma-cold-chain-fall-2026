-- Q2 (summary table): same result as q2_channel_revenue_margin.sql, read from agg_sales_month.
SELECT
    YearQuarter,
    ChannelGroup,
    ROUND(SUM(NetSalesAmountUSD), 2) AS NetRevenueUSD,
    ROUND(SUM(GrossMarginUSD), 2)    AS GrossMarginUSD,
    ROUND(100.0 * SUM(GrossMarginUSD) / NULLIF(SUM(NetSalesAmountUSD), 0), 2) AS GrossMarginPct,
    ROUND(100.0 * SUM(NetSalesAmountUSD)
          / SUM(SUM(NetSalesAmountUSD)) OVER (PARTITION BY YearQuarter), 2) AS RevenueSharePct
FROM gold.agg_sales_month
GROUP BY YearQuarter, ChannelGroup
ORDER BY YearQuarter, ChannelGroup;
