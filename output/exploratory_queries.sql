-- exploratory_queries.sql
-- Nifty 100 Financial Intelligence Platform — exploratory data-quality queries.
-- Run against data/nifty100.db (sqlite3 data/nifty100.db < exploratory_queries.sql).

-- Q01. Table row counts (coverage snapshot).
SELECT 'companies' AS table_name, COUNT(*) AS rows FROM companies
UNION ALL SELECT 'profitandloss', COUNT(*) FROM profitandloss
UNION ALL SELECT 'balancesheet', COUNT(*) FROM balancesheet
UNION ALL SELECT 'cashflow', COUNT(*) FROM cashflow
UNION ALL SELECT 'analysis', COUNT(*) FROM analysis
UNION ALL SELECT 'documents', COUNT(*) FROM documents
UNION ALL SELECT 'prosandcons', COUNT(*) FROM prosandcons
UNION ALL SELECT 'sectors', COUNT(*) FROM sectors
UNION ALL SELECT 'market_cap', COUNT(*) FROM market_cap
UNION ALL SELECT 'stock_prices', COUNT(*) FROM stock_prices;

-- Q02. Company coverage: distinct tickers per child table.
SELECT 'profitandloss' AS table_name, COUNT(DISTINCT company_id) AS companies FROM profitandloss
UNION ALL SELECT 'balancesheet', COUNT(DISTINCT company_id) FROM balancesheet
UNION ALL SELECT 'cashflow', COUNT(DISTINCT company_id) FROM cashflow
UNION ALL SELECT 'documents', COUNT(DISTINCT company_id) FROM documents
UNION ALL SELECT 'market_cap', COUNT(DISTINCT company_id) FROM market_cap;

-- Q03. Year distribution across the P&L history.
SELECT substr(year, 1, 4) AS fy, COUNT(*) AS rows, COUNT(DISTINCT company_id) AS companies
FROM profitandloss GROUP BY fy ORDER BY fy;

-- Q04. Companies with the fewest years of P&L history (coverage gaps).
SELECT company_id, COUNT(*) AS years FROM profitandloss
GROUP BY company_id HAVING years < 10 ORDER BY years ASC;

-- Q05. Null audit on the income statement.
SELECT
  SUM(sales IS NULL)           AS null_sales,
  SUM(operating_profit IS NULL) AS null_op_profit,
  SUM(net_profit IS NULL)      AS null_net_profit,
  SUM(eps IS NULL)             AS null_eps
FROM profitandloss;

-- Q06. Null audit on the balance sheet.
SELECT
  SUM(total_assets IS NULL)  AS null_total_assets,
  SUM(equity_capital IS NULL) AS null_equity,
  SUM(borrowings IS NULL)    AS null_borrowings
FROM balancesheet;

-- Q07. Sector composition (count of companies per broad sector).
SELECT broad_sector, COUNT(*) AS companies, ROUND(SUM(index_weight_pct), 2) AS weight_pct
FROM sectors GROUP BY broad_sector ORDER BY companies DESC;

-- Q08. Debt-free companies (zero borrowings in the latest year).
SELECT bs.company_id, bs.year, bs.borrowings
FROM balancesheet bs
JOIN (SELECT company_id, MAX(year) AS y FROM balancesheet GROUP BY company_id) m
  ON bs.company_id = m.company_id AND bs.year = m.y
WHERE COALESCE(bs.borrowings, 0) = 0 ORDER BY bs.company_id;

-- Q09. Negative net-profit years (loss-making company-years).
SELECT company_id, year, net_profit FROM profitandloss
WHERE net_profit < 0 ORDER BY net_profit ASC LIMIT 30;

-- Q10. Balance-sheet integrity violations (|assets - liabilities| / assets >= 1%).
SELECT company_id, year, total_assets, total_liabilities
FROM balancesheet
WHERE total_assets IS NOT NULL AND total_assets <> 0
  AND ABS(total_assets - total_liabilities) / total_assets >= 0.01
ORDER BY company_id, year;

-- Q11. Peer-group membership counts.
SELECT peer_group_name, COUNT(*) AS members,
       SUM(is_benchmark) AS benchmarks
FROM peer_groups GROUP BY peer_group_name ORDER BY peer_group_name;

-- Q12. Market-cap year coverage.
SELECT year, COUNT(*) AS companies FROM market_cap GROUP BY year ORDER BY year;
