-- Clean tradebook and closing prices (SQLite dialect; mirrors the SQL Server tables in sql_code/DDL)

DROP TABLE IF EXISTS trades;
CREATE TABLE trades (
    TradeID      INTEGER PRIMARY KEY,
    TradeDate    TEXT    NOT NULL,          -- YYYY-MM-DD
    TradeTime    TEXT    NOT NULL,          -- HH:MM:SS
    Server       TEXT,
    ManagerID    TEXT,
    UserID       TEXT    NOT NULL,          -- trader
    ClientID     TEXT,
    Exchange     TEXT    NOT NULL,
    StrategyID   INTEGER,
    SecurityType TEXT    NOT NULL,
    Symbol       TEXT    NOT NULL,
    ExpiryDate   TEXT,
    OptionType   TEXT,
    StrikePrice  REAL,
    Side         TEXT    NOT NULL CHECK (Side IN ('BUY', 'SELL')),
    Quantity     INTEGER NOT NULL CHECK (Quantity > 0),
    Price        REAL    NOT NULL CHECK (Price > 0)
);
CREATE INDEX ix_trades_contract ON trades (TradeDate, Symbol, SecurityType, ExpiryDate, OptionType, StrikePrice);
CREATE INDEX ix_trades_user     ON trades (UserID, TradeDate);

DROP TABLE IF EXISTS bhavcopy;
CREATE TABLE bhavcopy (
    TradeDate    TEXT NOT NULL,
    Symbol       TEXT NOT NULL,
    SecurityType TEXT NOT NULL,
    ExpiryDate   TEXT NOT NULL,
    OptionType   TEXT NOT NULL,
    StrikePrice  REAL NOT NULL,
    ClosePrice   REAL NOT NULL,
    PRIMARY KEY (TradeDate, Symbol, SecurityType, ExpiryDate, OptionType, StrikePrice)
);
