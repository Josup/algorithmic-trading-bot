import os
from dotenv import load_dotenv

load_dotenv()

# Alpaca credentials
API_KEY = os.getenv("ALPACA_API_KEY")
SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")
BASE_URL = os.getenv("ALPACA_BASE_URL", "https://paper-api.alpaca.markets")

# Strategy parameters
WATCHLIST = [
    # Energy (geopolitical tailwind)
    "XLE", "XOM", "CVX", "COP", "SLB", "MPC", "PSX", "VLO", "HAL", "OXY",
    # Tech (large cap, clean technicals)
    "AAPL", "MSFT", "GOOGL", "META", "AMZN", "NVDA", "AMD", "INTC", "QCOM", "TXN",
    # Financials
    "JPM", "BAC", "GS", "MS", "WFC", "C", "AXP", "BLK", "SCHW", "USB",
    # Healthcare
    "JNJ", "UNH", "PFE", "ABBV", "MRK", "CVS", "MDT", "BMY", "AMGN", "GILD",
    # Consumer / Industrial
    "WMT", "HD", "LOW", "TGT", "COST", "NKE", "MCD", "SBUX", "DIS", "F",
]

# Sector mapping for diversification enforcement
# Max 1 position per sector at a time to avoid correlated bets
SECTOR_MAP = {
    "XLE": "energy",  "XOM": "energy",  "CVX": "energy",  "COP": "energy",
    "SLB": "energy",  "MPC": "energy",  "PSX": "energy",  "VLO": "energy",
    "HAL": "energy",  "OXY": "energy",
    "AAPL": "tech",   "MSFT": "tech",   "GOOGL": "tech",  "META": "tech",
    "AMZN": "tech",   "NVDA": "tech",   "AMD": "tech",    "INTC": "tech",
    "QCOM": "tech",   "TXN": "tech",
    "JPM": "financials", "BAC": "financials", "GS": "financials", "MS": "financials",
    "WFC": "financials", "C": "financials",   "AXP": "financials", "BLK": "financials",
    "SCHW": "financials","USB": "financials",
    "JNJ": "healthcare", "UNH": "healthcare", "PFE": "healthcare", "ABBV": "healthcare",
    "MRK": "healthcare", "CVS": "healthcare", "MDT": "healthcare", "BMY": "healthcare",
    "AMGN": "healthcare","GILD": "healthcare",
    "WMT": "consumer",  "HD": "consumer",   "LOW": "consumer",  "TGT": "consumer",
    "COST": "consumer", "NKE": "consumer",  "MCD": "consumer",  "SBUX": "consumer",
    "DIS": "consumer",  "F": "consumer",
}

# Mean-reversion entry signals
RSI_OVERSOLD = 35          # Tighter on hourly to keep win rate high
RSI_OVERBOUGHT = 70        # Sell when RSI rises above this
BB_PERIOD = 20             # Bollinger Band period
BB_STD = 2.0               # Bollinger Band standard deviations
RSI_PERIOD = 14

# Position sizing
MAX_POSITION_VALUE = 1000  # Max $ per position — PAPER TRADING
LIVE_POSITION_VALUE = 100  # Max $ per position — LIVE ($1k account, 8-10 positions + cash buffer)
                           # To go live: replace MAX_POSITION_VALUE with LIVE_POSITION_VALUE in place_buy/place_short

MIN_STOCK_PRICE = 30       # Skip stocks under $30 — reduces slippage on cheap/illiquid names
MAX_POSITIONS = 8          # Hold max 8 stocks at once
STOP_LOSS_PCT = 0.035      # 3.5% stop loss (tighter — prevents gap blowouts & outlier losses)
TAKE_PROFIT_PCT = 0.12     # 12% take profit — let winners run
                           # NOTE: Profit factor is 0.36x (avg loss 2.7x avg win). Iterate on TP next.

# Timeframe
BAR_TIMEFRAME = "1Hour"    # Hourly bars for more signals
LOOKBACK_DAYS = 30         # Days of history (30 days = ~195 hourly bars)
