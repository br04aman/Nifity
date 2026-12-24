-- Nifty 100 Financial Intelligence Platform — SQLite schema
-- 10 ETL tables + peer_groups + financial_ratios_source reference, plus
-- derived analytics tables (financial_ratios, capital_allocation, peer_percentiles).
-- NOTE: foreign-key enforcement is toggled by the loader (off during rebuild,
-- on during inserts); it is deliberately not forced here.

DROP TABLE IF EXISTS companies;
CREATE TABLE companies (
    id               TEXT PRIMARY KEY,          -- NSE ticker
    company_logo     TEXT,
    company_name     TEXT NOT NULL,
    chart_link       TEXT,
    about_company    TEXT,
    website          TEXT,
    nse_profile      TEXT,
    bse_profile      TEXT,
    face_value       REAL,
    book_value       REAL,
    roce_percentage  REAL,
    roe_percentage   REAL
);

DROP TABLE IF EXISTS profitandloss;
CREATE TABLE profitandloss (
    id                  INTEGER,
    company_id          TEXT NOT NULL,
    year                TEXT NOT NULL,
    sales               REAL,
    expenses            REAL,
    operating_profit    REAL,
    opm_percentage      REAL,
    other_income        REAL,
    interest            REAL,
    depreciation        REAL,
    profit_before_tax   REAL,
    tax_percentage      REAL,
    net_profit          REAL,
    eps                 REAL,
    dividend_payout     REAL,
    PRIMARY KEY (company_id, year),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS balancesheet;
CREATE TABLE balancesheet (
    id                  INTEGER,
    company_id          TEXT NOT NULL,
    year                TEXT NOT NULL,
    equity_capital      REAL,
    reserves            REAL,
    borrowings          REAL,
    other_liabilities   REAL,
    total_liabilities   REAL,
    fixed_assets        REAL,
    cwip                REAL,
    investments         REAL,
    other_asset         REAL,
    total_assets        REAL,
    PRIMARY KEY (company_id, year),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS cashflow;
CREATE TABLE cashflow (
    id                  INTEGER,
    company_id          TEXT NOT NULL,
    year                TEXT NOT NULL,
    operating_activity  REAL,
    investing_activity  REAL,
    financing_activity  REAL,
    net_cash_flow       REAL,
    PRIMARY KEY (company_id, year),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS analysis;
CREATE TABLE analysis (
    id                       INTEGER,
    company_id               TEXT PRIMARY KEY,
    compounded_sales_growth  TEXT,
    compounded_profit_growth TEXT,
    stock_price_cagr         TEXT,
    roe                      TEXT,
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS documents;
CREATE TABLE documents (
    id             INTEGER,
    company_id     TEXT NOT NULL,
    Year           INTEGER NOT NULL,
    Annual_Report  TEXT,
    PRIMARY KEY (company_id, Year),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS prosandcons;
CREATE TABLE prosandcons (
    id          INTEGER,
    company_id  TEXT NOT NULL,
    pros        TEXT,
    cons        TEXT,
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS sectors;
CREATE TABLE sectors (
    id                  INTEGER,
    company_id          TEXT PRIMARY KEY,
    broad_sector        TEXT,
    sub_sector          TEXT,
    index_weight_pct    REAL,
    market_cap_category TEXT,
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS market_cap;
CREATE TABLE market_cap (
    id                     INTEGER,
    company_id             TEXT NOT NULL,
    year                   INTEGER NOT NULL,
    market_cap_crore       REAL,
    enterprise_value_crore REAL,
    pe_ratio               REAL,
    pb_ratio               REAL,
    ev_ebitda              REAL,
    dividend_yield_pct     REAL,
    PRIMARY KEY (company_id, year),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS stock_prices;
CREATE TABLE stock_prices (
    id             INTEGER,
    company_id     TEXT NOT NULL,
    date           TEXT NOT NULL,
    open_price     REAL,
    high_price     REAL,
    low_price      REAL,
    close_price    REAL,
    volume         INTEGER,
    adjusted_close REAL,
    PRIMARY KEY (company_id, date),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS peer_groups;
CREATE TABLE peer_groups (
    id               INTEGER,
    peer_group_name  TEXT NOT NULL,
    company_id       TEXT NOT NULL,
    is_benchmark     INTEGER,
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

-- Reference copy of the supplied pre-computed KPI table (cross-validation only).
DROP TABLE IF EXISTS financial_ratios_source;
CREATE TABLE financial_ratios_source (
    id                            INTEGER,
    company_id                    TEXT NOT NULL,
    year                          TEXT NOT NULL,
    net_profit_margin_pct         REAL,
    operating_profit_margin_pct   REAL,
    return_on_equity_pct          REAL,
    debt_to_equity                REAL,
    interest_coverage             REAL,
    asset_turnover                REAL,
    free_cash_flow_cr             REAL,
    capex_cr                      REAL,
    earnings_per_share            REAL,
    book_value_per_share          REAL,
    dividend_payout_ratio_pct     REAL,
    total_debt_cr                 REAL,
    cash_from_operations_cr       REAL
);

-- ---------------------------------------------------------------------------
-- Derived analytics tables
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS financial_ratios;
CREATE TABLE financial_ratios (
    company_id                    TEXT NOT NULL,
    year                          TEXT NOT NULL,
    net_profit_margin_pct         REAL,
    operating_profit_margin_pct   REAL,
    ebit_margin_pct               REAL,
    return_on_equity_pct          REAL,
    return_on_capital_employed_pct REAL,
    return_on_assets_pct          REAL,
    debt_to_equity                REAL,
    interest_coverage             REAL,
    net_debt_cr                   REAL,
    net_debt_to_ebitda            REAL,
    asset_turnover                REAL,
    fixed_asset_turnover          REAL,
    working_capital_days          REAL,
    revenue_cagr_3yr              REAL,
    revenue_cagr_5yr              REAL,
    revenue_cagr_10yr             REAL,
    pat_cagr_3yr                  REAL,
    pat_cagr_5yr                  REAL,
    eps_cagr_5yr                  REAL,
    fcf_cagr_5yr                  REAL,
    free_cash_flow_cr             REAL,
    cfo_pat_ratio                 REAL,
    capex_intensity_pct           REAL,
    fcf_conversion_pct            REAL,
    earnings_per_share            REAL,
    book_value_per_share          REAL,
    dividend_payout_ratio_pct     REAL,
    total_debt_cr                 REAL,
    cash_from_operations_cr       REAL,
    capex_cr                      REAL,
    sales                         REAL,
    net_profit                    REAL,
    cfo_sign                      TEXT,
    cfi_sign                      TEXT,
    cff_sign                      TEXT,
    capital_allocation_pattern    TEXT,
    cagr_flag                     TEXT,
    PRIMARY KEY (company_id, year),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS capital_allocation;
CREATE TABLE capital_allocation (
    company_id          TEXT NOT NULL,
    year                TEXT NOT NULL,
    cfo_sign            TEXT,
    cfi_sign            TEXT,
    cff_sign            TEXT,
    pattern_label       TEXT,
    PRIMARY KEY (company_id, year),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

DROP TABLE IF EXISTS peer_percentiles;
CREATE TABLE peer_percentiles (
    company_id      TEXT NOT NULL,
    peer_group_name TEXT NOT NULL,
    metric          TEXT NOT NULL,
    year            TEXT,
    value           REAL,
    percentile_rank REAL,
    PRIMARY KEY (company_id, peer_group_name, metric, year)
);
