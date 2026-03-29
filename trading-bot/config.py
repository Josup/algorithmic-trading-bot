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

# Mean-reversion entry signals
RSI_OVERSOLD = 35          # Tighter on hourly to keep win rate high
RSI_OVERBOUGHT = 60        # Sell when RSI rises above this
BB_PERIOD = 20             # Bollinger Band period
BB_STD = 2.0               # Bollinger Band standard deviations
RSI_PERIOD = 14

# Position sizing
MAX_POSITION_VALUE = 50    # Max $ per position (fits $100-200 account)
MAX_POSITIONS = 5          # Hold max 5 stocks at once
STOP_LOSS_PCT = 0.05       # 5% stop loss
TAKE_PROFIT_PCT = 0.08     # 8% take profit

# Timeframe
BAR_TIMEFRAME = "1Hour"    # Hourly bars for more signals
LOOKBACK_DAYS = 30         # Days of history (30 days = ~195 hourly bars)
