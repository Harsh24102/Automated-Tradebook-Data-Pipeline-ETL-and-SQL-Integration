-- Reporting views: the same logic as the net buy/sell and M2M queries in sql_code/, simplified.

-- Net position and mark-to-market P&L per trader, contract and day.
-- M2M P&L = sell value - buy value + open quantity x day's closing price
DROP VIEW IF EXISTS v_daily_m2m;
CREATE VIEW v_daily_m2m AS
WITH net AS (
    SELECT TradeDate, UserID, ManagerID, Exchange, Symbol, SecurityType, ExpiryDate, OptionType, StrikePrice,
           SUM(CASE WHEN Side = 'BUY'  THEN Quantity ELSE 0 END)          AS BuyQty,
           SUM(CASE WHEN Side = 'SELL' THEN Quantity ELSE 0 END)          AS SellQty,
           SUM(CASE WHEN Side = 'BUY'  THEN Quantity * Price ELSE 0 END)  AS BuyValue,
           SUM(CASE WHEN Side = 'SELL' THEN Quantity * Price ELSE 0 END)  AS SellValue,
           COUNT(*)                                                        AS Trades
    FROM trades
    GROUP BY TradeDate, UserID, ManagerID, Exchange, Symbol, SecurityType, ExpiryDate, OptionType, StrikePrice
)
SELECT n.*,
       n.BuyQty - n.SellQty                                              AS NetQty,
       b.ClosePrice,
       n.SellValue - n.BuyValue + (n.BuyQty - n.SellQty) * b.ClosePrice  AS M2M
FROM net n
JOIN bhavcopy b USING (TradeDate, Symbol, SecurityType, ExpiryDate, OptionType, StrikePrice);

-- Daily P&L for the whole desk
DROP VIEW IF EXISTS v_desk_daily;
CREATE VIEW v_desk_daily AS
SELECT TradeDate,
       SUM(Trades)                 AS Trades,
       SUM(BuyValue + SellValue)   AS Turnover,
       ROUND(SUM(M2M), 2)          AS M2M
FROM v_daily_m2m
GROUP BY TradeDate;

-- Trader scorecard
DROP VIEW IF EXISTS v_trader_summary;
CREATE VIEW v_trader_summary AS
SELECT UserID, ManagerID,
       SUM(Trades)                                         AS Trades,
       ROUND(SUM(BuyValue + SellValue), 0)                 AS Turnover,
       ROUND(SUM(M2M), 2)                                  AS M2M,
       COUNT(DISTINCT TradeDate)                           AS DaysTraded,
       ROUND(1.0 * SUM(CASE WHEN M2M > 0 THEN 1 ELSE 0 END) / COUNT(*), 3) AS WinRate
FROM v_daily_m2m
GROUP BY UserID, ManagerID;

-- P&L by exchange segment
DROP VIEW IF EXISTS v_segment_summary;
CREATE VIEW v_segment_summary AS
SELECT Exchange, SecurityType, Symbol,
       SUM(Trades) AS Trades,
       ROUND(SUM(BuyValue + SellValue), 0) AS Turnover,
       ROUND(SUM(M2M), 2) AS M2M
FROM v_daily_m2m
GROUP BY Exchange, SecurityType, Symbol;

-- Anomalies: trades far from the day's closing price, or outside market hours
DROP VIEW IF EXISTS v_anomalies;
CREATE VIEW v_anomalies AS
SELECT t.TradeID, t.TradeDate, t.TradeTime, t.UserID, t.Exchange, t.Symbol, t.SecurityType,
       t.OptionType, t.StrikePrice, t.Side, t.Quantity, t.Price, b.ClosePrice,
       ROUND(100.0 * (t.Price - b.ClosePrice) / b.ClosePrice, 1) AS PctFromClose,
       CASE
           WHEN ABS(t.Price - b.ClosePrice) / b.ClosePrice > 0.30 THEN 'Price far from close'
           WHEN t.Exchange IN ('NSE', 'BSE') AND (t.TradeTime < '09:15:00' OR t.TradeTime > '15:30:00') THEN 'Outside market hours'
           WHEN t.Exchange = 'MCX' AND (t.TradeTime < '09:00:00' OR t.TradeTime > '23:30:00') THEN 'Outside market hours'
       END AS Reason
FROM trades t
JOIN bhavcopy b USING (TradeDate, Symbol, SecurityType, ExpiryDate, OptionType, StrikePrice)
WHERE ABS(t.Price - b.ClosePrice) / b.ClosePrice > 0.30
   OR (t.Exchange IN ('NSE', 'BSE') AND (t.TradeTime < '09:15:00' OR t.TradeTime > '15:30:00'))
   OR (t.Exchange = 'MCX' AND (t.TradeTime < '09:00:00' OR t.TradeTime > '23:30:00'));
