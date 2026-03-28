import os
from dotenv import load_dotenv

load_dotenv()

# Alpaca credentials
API_KEY = os.getenv("ALPACA_API_KEY")
SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")
BASE_URL = os.getenv("ALPACA_BASE_URL", "https://paper-api.alpaca.markets")

# Strategy parameters
WATCHLIST = [
    # Quality stocks - fractional shares used so price doesn't matter
    "AAPL", "MSFT", "GOOGL", "AMZN", "META",
    "NVDA", "TSLA", "AMD", "JPM", "BAC",
    "SPY", "QQQ", "XOM", "WMT", "INTC",
    "DIS", "NFLX", "UBER", "PYPL", "COIN"
]

# Mean-reversion entry signals
RSI_OVERSOLD = 40          # Buy when RSI drops below this
RSI_OVERBOUGHT = 60        # Sell when RSI rises above this
BB_PERIOD = 20             # Bollinger Band period
BB_STD = 2.0               # Bollinger Band standard deviations
RSI_PERIOD = 14

# Position sizing
MAX_POSITION_VALUE = 50    # Max $ per position (fits $100-200 account)
MAX_POSITIONS = 3          # Hold max 3 stocks at once
STOP_LOSS_PCT = 0.05       # 5% stop loss
TAKE_PROFIT_PCT = 0.08     # 8% take profit

# Timeframe
BAR_TIMEFRAME = "1Day"     # Daily bars for swing trading
LOOKBACK_DAYS = 60         # Days of history to analyze
