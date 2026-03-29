"""
News sentiment filter using Alpaca's News API.

Fetches recent headlines for a symbol and returns a sentiment score:
  > 0  = positive / bullish
  = 0  = neutral
  < 0  = negative / bearish (avoid buying)

Uses simple keyword-based scoring — fast, free, no extra API keys needed.
"""

import logging
from datetime import datetime, timedelta, timezone
from alpaca.data.historical.news import NewsClient
from alpaca.data.requests import NewsRequest

log = logging.getLogger(__name__)

# --- Keyword lists ---
BEARISH_WORDS = [
    "downgrade", "downgraded", "cut", "miss", "misses", "missed",
    "disappoints", "disappointing", "disappointed", "recall", "recalled",
    "lawsuit", "sued", "investigation", "fraud", "scandal", "bankruptcy",
    "bankrupt", "layoff", "layoffs", "restructuring", "guidance cut",
    "warning", "lowered", "loss", "losses", "declining", "decline",
    "selloff", "sell-off", "crash", "plunge", "plunges", "plunged",
    "slump", "slumps", "slumped", "tumble", "tumbles", "tumbled",
    "concerns", "risk", "risks", "headwinds", "worries", "fears",
    "weak", "weakness", "below expectations", "shortfall",
]

BULLISH_WORDS = [
    "upgrade", "upgraded", "beat", "beats", "beat expectations",
    "record", "surge", "surges", "surged", "rally", "rallies", "rallied",
    "growth", "profit", "profits", "gains", "gain", "strong", "strength",
    "outperform", "buy rating", "price target raised", "raised guidance",
    "positive", "momentum", "breakout", "expansion", "deal", "partnership",
    "dividend", "buyback", "share repurchase",
]


def _score_headline(text: str) -> float:
    """Return a sentiment score for a single headline. Range roughly -3 to +3."""
    text_lower = text.lower()
    score = 0.0
    for word in BEARISH_WORDS:
        if word in text_lower:
            score -= 1.0
    for word in BULLISH_WORDS:
        if word in text_lower:
            score += 1.0
    return score


def get_news_sentiment(symbol: str, api_key: str, secret_key: str, lookback_hours: int = 24) -> dict:
    """
    Fetch recent news for symbol and return sentiment summary.

    Returns:
        {
            "score": float,       # aggregate sentiment (-N to +N)
            "articles": int,      # number of articles found
            "verdict": str,       # "bullish" | "neutral" | "bearish"
            "ok_to_buy": bool,    # False if strongly negative news
        }
    """
    try:
        client = NewsClient(api_key=api_key, secret_key=secret_key)
        start = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)

        req = NewsRequest(
            symbols=[symbol],
            start=start,
            limit=10,
            sort="desc",
        )
        news = client.get_news(req)

        articles = list(news)
        if not articles:
            return {"score": 0.0, "articles": 0, "verdict": "neutral", "ok_to_buy": True}

        total_score = 0.0
        for article in articles:
            headline = getattr(article, "headline", "") or ""
            summary = getattr(article, "summary", "") or ""
            total_score += _score_headline(headline + " " + summary)

        avg_score = total_score / len(articles)

        if avg_score <= -0.5:
            verdict = "bearish"
            ok_to_buy = False
        elif avg_score >= 0.5:
            verdict = "bullish"
            ok_to_buy = True
        else:
            verdict = "neutral"
            ok_to_buy = True

        log.debug(f"News [{symbol}]: {len(articles)} articles, score={avg_score:.2f}, verdict={verdict}")
        return {
            "score": round(avg_score, 3),
            "articles": len(articles),
            "verdict": verdict,
            "ok_to_buy": ok_to_buy,
        }

    except Exception as e:
        # If news fetch fails, don't block trading — just return neutral
        log.warning(f"News fetch failed for {symbol}: {e}")
        return {"score": 0.0, "articles": 0, "verdict": "neutral", "ok_to_buy": True}
