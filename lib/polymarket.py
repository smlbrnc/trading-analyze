import json
import re
import urllib.error
import urllib.parse
import urllib.request

DATA_API = "https://data-api.polymarket.com"
GAMMA_API = "https://gamma-api.polymarket.com"
CLOB_API = "https://clob.polymarket.com"
PAGE_SIZE = 500
MAX_PAGES = 200

EMPTY_SETTLEMENT = {
    "resolved": False,
    "winner": None,
    "settlementPrices": [],
    "outcomes": [],
    "tokenIds": [],
}

WALLET_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")


def _fetch_json(url: str) -> list | dict:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PolymarketTradeExporter/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _parse_json_array(value) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value:
        return json.loads(value)
    return []


def fetch_market_by_slug(slug: str) -> dict | None:
    trimmed = slug.strip()
    if not trimmed:
        return None

    encoded = urllib.parse.quote(trimmed, safe="")

    # Doğru endpoint: /markets/slug/{slug} (eski marketler için de çalışır)
    try:
        market = _fetch_json(f"{GAMMA_API}/markets/slug/{encoded}")
        if isinstance(market, dict) and market.get("conditionId"):
            return market
    except urllib.error.HTTPError:
        pass

    # Eski query param fallback
    markets = _fetch_json(f"{GAMMA_API}/markets?slug={encoded}")
    if markets:
        return markets[0]

    return None


def fetch_market_by_condition_id(condition_id: str) -> dict | None:
    if not condition_id:
        return None
    url = f"{CLOB_API}/markets/{condition_id}"
    try:
        return _fetch_json(url)
    except urllib.error.HTTPError:
        return None


def resolve_market_slug(slug: str) -> dict | None:
    m = fetch_market_by_slug(slug)
    if not m:
        return None
    return {
        "conditionId": m.get("conditionId"),
        "slug": m.get("slug"),
        "question": m.get("question"),
    }


def is_market_resolved(market: dict) -> bool:
    if market.get("umaResolutionStatus") == "resolved":
        return True
    if not market.get("closed"):
        return False
    prices = [float(p) for p in _parse_json_array(market.get("outcomePrices"))]
    return bool(prices) and max(prices) >= 0.95


def get_market_settlement_from_clob(market: dict) -> dict:
    tokens = market.get("tokens") or []
    if not tokens:
        return dict(EMPTY_SETTLEMENT)

    outcomes = [t.get("outcome", "") for t in tokens]
    token_ids = [t.get("token_id", "") for t in tokens]
    has_winner = any(t.get("winner") for t in tokens)
    resolved = bool(market.get("closed")) and has_winner

    if resolved:
        settlement = [1.0 if t.get("winner") else 0.0 for t in tokens]
        winner = next(t["outcome"] for t in tokens if t.get("winner"))
    else:
        settlement = [float(t.get("price") or 0) for t in tokens]
        winner_index = max(range(len(settlement)), key=lambda i: settlement[i])
        winner = outcomes[winner_index]

    return {
        "resolved": resolved,
        "winner": winner,
        "winnerIndex": outcomes.index(winner) if winner in outcomes else 0,
        "settlementPrices": settlement,
        "outcomes": outcomes,
        "tokenIds": token_ids,
    }


def get_market_settlement_from_gamma(market: dict) -> dict:
    outcomes = _parse_json_array(market.get("outcomes"))
    prices = [float(p) for p in _parse_json_array(market.get("outcomePrices"))]

    if not outcomes or not prices or len(outcomes) != len(prices):
        return dict(EMPTY_SETTLEMENT)

    winner_index = max(range(len(prices)), key=lambda i: prices[i])
    resolved = is_market_resolved(market)

    if resolved:
        settlement = [0.0] * len(prices)
        settlement[winner_index] = 1.0
    else:
        settlement = prices

    return {
        "resolved": resolved,
        "winner": outcomes[winner_index],
        "winnerIndex": winner_index,
        "settlementPrices": settlement,
        "outcomes": outcomes,
        "tokenIds": _parse_json_array(market.get("clobTokenIds")),
    }


def resolve_market_settlement(slug: str, condition_id: str) -> dict:
    """Gamma slug lookup, ardından CLOB conditionId fallback."""
    if slug and slug != "(bilinmeyen)":
        gamma_market = fetch_market_by_slug(slug)
        if gamma_market:
            settlement = get_market_settlement_from_gamma(gamma_market)
            if settlement.get("settlementPrices"):
                settlement["source"] = "gamma"
                return settlement

    if condition_id:
        clob_market = fetch_market_by_condition_id(condition_id)
        if clob_market:
            settlement = get_market_settlement_from_clob(clob_market)
            settlement["source"] = "clob"
            return settlement

    return dict(EMPTY_SETTLEMENT)


def _outcome_index(trade: dict, settlement: dict) -> int | None:
    token_ids = settlement.get("tokenIds") or []
    asset = trade.get("asset")
    if asset and asset in token_ids:
        return token_ids.index(asset)

    outcomes = settlement.get("outcomes") or []
    idx = trade.get("outcomeIndex")
    if isinstance(idx, int) and 0 <= idx < len(outcomes):
        return idx
    outcome = trade.get("outcome")
    if outcome in outcomes:
        return outcomes.index(outcome)
    return None


def calculate_trade_pnl(trade: dict, settlement: dict) -> float:
    prices = settlement.get("settlementPrices") or []
    idx = _outcome_index(trade, settlement)
    if idx is None or idx >= len(prices):
        return 0.0

    settle_price = float(prices[idx])
    size = float(trade.get("size") or 0)
    usdc = float(trade.get("usdcSize") or 0)
    if not usdc and size:
        usdc = size * float(trade.get("price") or 0)

    if trade.get("side") == "BUY":
        return size * settle_price - usdc
    if trade.get("side") == "SELL":
        return usdc - size * settle_price
    return 0.0


def compute_slug_stats(trades: list) -> dict:
    grouped: dict[str, list] = {}
    for trade in trades:
        slug = trade.get("slug") or "(bilinmeyen)"
        grouped.setdefault(slug, []).append(trade)

    settlement_cache: dict[str, dict] = {}
    stats: dict[str, dict] = {}

    for slug, slug_trades in grouped.items():
        condition_id = slug_trades[0].get("conditionId") or ""
        cache_key = condition_id or slug

        if cache_key not in settlement_cache:
            settlement_cache[cache_key] = resolve_market_settlement(slug, condition_id)

        settlement = settlement_cache[cache_key]

        volume = sum(float(t.get("usdcSize") or 0) for t in slug_trades)
        pnl = sum(calculate_trade_pnl(t, settlement) for t in slug_trades)
        buys = sum(1 for t in slug_trades if t.get("side") == "BUY")
        sells = sum(1 for t in slug_trades if t.get("side") == "SELL")

        last_trade_at = max((t.get("timestamp") or 0) for t in slug_trades)

        stats[slug] = {
            "slug": slug,
            "title": slug_trades[0].get("title") or "",
            "tradeCount": len(slug_trades),
            "buys": buys,
            "sells": sells,
            "volume": round(volume, 4),
            "pnl": round(pnl, 4),
            "resolved": settlement["resolved"],
            "winner": settlement["winner"],
            "lastTradeAt": last_trade_at,
        }

    return stats


def fetch_wallet_trades(wallet: str, filters: dict) -> list:
    normalized = wallet.strip().lower()
    if not WALLET_RE.match(normalized):
        raise ValueError("Geçersiz cüzdan adresi. 0x ile başlayan 42 karakter olmalı.")

    condition_id = filters.get("conditionId")
    market_slug = (filters.get("marketSlug") or "").strip()

    if market_slug and not condition_id:
        market = resolve_market_slug(market_slug)
        if market:
            condition_id = market["conditionId"]
        # Slug API'de bulunamazsa yine de trade'leri çekip slug ile filtreleriz

    start_time = int(filters.get("startTime") or 0)
    end_time = int(filters.get("endTime") or 0)
    side = filters.get("side")

    all_trades: list = []
    offset = 0

    for _ in range(MAX_PAGES):
        params = {
            "user": normalized,
            "type": "TRADE",
            "limit": str(PAGE_SIZE),
            "offset": str(offset),
            "sortBy": "TIMESTAMP",
            "sortDirection": "DESC",
        }
        if start_time:
            params["start"] = str(start_time)
        if end_time:
            params["end"] = str(end_time)
        if condition_id:
            params["market"] = condition_id
        if side:
            params["side"] = side

        url = f"{DATA_API}/activity?{urllib.parse.urlencode(params)}"
        batch = _fetch_json(url)
        if not batch:
            break

        all_trades.extend(batch)

        if len(batch) < PAGE_SIZE:
            break

        oldest = batch[-1].get("timestamp", 0)
        if start_time and oldest < start_time:
            break

        offset += PAGE_SIZE

    result = []
    slug_lower = market_slug.lower() if market_slug else None

    for trade in all_trades:
        ts = trade.get("timestamp", 0)
        if start_time and ts < start_time:
            continue
        if end_time and ts > end_time:
            continue
        if slug_lower and trade.get("slug", "").lower() != slug_lower:
            continue
        result.append(trade)

    result.sort(key=lambda t: t.get("timestamp") or 0, reverse=True)
    return result
