"""Fetch daily prices + 5-day history.

Each asset is fetched once per day and cached in data/YYYY-MM-DD/_assets/<id>.json, so the
English, Arabic and Hebrew videos share one download. Each video's exact input is also written to
data/YYYY-MM-DD/<lang>/<set>.json, so every video is reproducible.
"""
from __future__ import annotations

import json
import time
from datetime import date as _date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yfinance as yf

COINGECKO = "https://api.coingecko.com/api/v3"
SPARK_POINTS = 6  # 6 closes = 5 daily moves


def _from_closes(closes: list[float], as_of: str) -> dict:
    if len(closes) < 2:
        raise RuntimeError("not enough history")
    return {
        "price": closes[-1],
        "prev_close": closes[-2],
        "change_pct": (closes[-1] / closes[-2] - 1) * 100,
        "spark": closes[-SPARK_POINTS:],
        "week_ago": closes[-SPARK_POINTS] if len(closes) >= SPARK_POINTS else closes[0],
        "as_of": as_of,
    }


def market_state(market: dict | None, now: datetime) -> tuple[bool, str | None]:
    """(still_open_today, last session date that should be complete by now) for an exchange.

    Used so an evening run never reports a half-finished trading day, and only flags a market
    as stale when it missed a session it should have had (e.g. a holiday)."""
    if not market:
        return False, None
    tz = ZoneInfo(market["tz"])
    local = now.astimezone(tz)
    hh, mm = (int(x) for x in market["close"].split(":"))
    trading_day = local.weekday() in market["days"]
    closed_today = trading_day and (local.hour, local.minute) >= (hh, mm)
    still_open = trading_day and not closed_today
    d = local.date() if closed_today else local.date() - timedelta(days=1)
    while d.weekday() not in market["days"]:
        d -= timedelta(days=1)
    return still_open, d.isoformat()


def _completed(series, market: dict | None, now: datetime):
    """Drop today's partial bar while the market is still trading."""
    still_open, _ = market_state(market, now)
    if still_open and len(series):
        today_local = now.astimezone(ZoneInfo(market["tz"])).date()
        if series.index[-1].date() == today_local:
            return series.iloc[:-1]
    return series


def _fill_gap(series, market: dict | None, now: datetime, hourly):
    """Yahoo sometimes drops a whole daily bar (e.g. Dec 22 2026 for US indices) while hourly bars
    for that session exist. Rebuild each missing completed session from its last hourly close.
    `hourly` is a callable returning the hourly Close series (only called when a gap exists)."""
    import pandas as pd
    _, expected = market_state(market, now)
    if not expected or not len(series) or series.index[-1].date().isoformat() >= expected:
        return series
    h = hourly()
    if h is None or not len(h):
        return series
    h = h.dropna()
    tz = ZoneInfo(market["tz"])
    last = series.index[-1].date()
    add = {}
    for ts, val in h.items():
        d = ts.astimezone(tz).date()
        if last < d and d.isoformat() <= expected and d.weekday() in market["days"]:
            add[d] = float(val)  # keeps the day's last hourly close
    if not add:
        return series
    idx = [pd.Timestamp(d.isoformat()).tz_localize(series.index.tz) for d in sorted(add)]
    print(f"[fetch] filled missing daily bar(s) {', '.join(str(d) for d in sorted(add))} from hourly data")
    return pd.concat([series, pd.Series([add[d] for d in sorted(add)], index=idx)])


def _week_ref(col, market: dict | None):
    """Last close before the current trading week began (week starts Sunday for Sun-Thu markets,
    Monday otherwise), so week-in-review is "this week" even with holidays or missing bars."""
    days = market["days"] if market else [0, 1, 2, 3, 4]
    start_wd = 6 if 6 in days else 0
    last = col.index[-1].date()
    week_start = last - timedelta(days=(last.weekday() - start_wd) % 7)
    prior = col[[i.date() < week_start for i in col.index]]
    return float(prior.iloc[-1]) if len(prior) else None


def _yahoo(symbol: str, market: dict | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    hist = yf.Ticker(symbol).history(period="1mo", interval="1d", auto_adjust=False)
    # Yahoo sometimes serves a placeholder bar (High/Low 0, no intraday data), e.g. CL=F on
    # Dec 31 2026 with a bogus +6% close. Never trust a bar without a real trading range.
    if len(hist) and (hist["High"].iloc[-1] <= 0 or hist["Low"].iloc[-1] <= 0):
        print(f"[fetch] {symbol}: ignoring placeholder bar {hist.index[-1].date()} (no high/low)")
        hist = hist.iloc[:-1]
    col = _completed(hist["Close"].dropna(), market, now)
    col = _fill_gap(col, market, now, lambda: yf.Ticker(symbol).history(period="1mo", interval="1h")["Close"])
    closes = [float(c) for c in col.tolist()]
    if len(closes) < 2:
        raise RuntimeError(f"Yahoo returned no history for {symbol}")
    row = _from_closes(closes, col.index[-1].isoformat())
    row["week_ago"] = _week_ref(col, market) or row["week_ago"]
    row["expected_session"] = market_state(market, now)[1]
    return row


_CG = requests.Session()
_CG.headers["accept"] = "application/json"


def _cg_get(path: str, params: dict, attempts: int = 6) -> dict:
    """CoinGecko's free tier rate-limits bursts (429 / empty body): pace and back off."""
    r = None
    for i in range(attempts):
        time.sleep(1.2)
        r = _CG.get(f"{COINGECKO}{path}", params=params, timeout=20)
        if r.status_code == 200 and r.content:
            return r.json()
        wait = min(60, 5 * 2 ** i)
        print(f"[fetch] CoinGecko {r.status_code} on {path}, retrying in {wait}s")
        time.sleep(wait)
    r.raise_for_status()
    raise RuntimeError(f"CoinGecko: no data for {path}")


def _coingecko(coin_id: str) -> dict:
    spot = _cg_get("/simple/price", {"ids": coin_id, "vs_currencies": "usd", "include_24hr_change": "true",
                                      "include_last_updated_at": "true"})[coin_id]
    chart = _cg_get(f"/coins/{coin_id}/market_chart",
                    {"vs_currency": "usd", "days": 7, "interval": "daily"})
    daily = [float(p[1]) for p in chart.get("prices", [])]
    spark = (daily[:-1] + [float(spot["usd"])])[-SPARK_POINTS:] if daily else [float(spot["usd"])]
    return {
        "price": float(spot["usd"]),
        "change_pct": float(spot["usd_24h_change"]),
        "spark": spark,
        "week_ago": daily[0] if daily else float(spot["usd"]),
        "as_of": datetime.fromtimestamp(spot["last_updated_at"], tz=timezone.utc).isoformat(),
        "always_live": True,
    }


def _top_mover(universe: list[str], market: dict | None = None) -> dict:
    """Biggest absolute daily move among a list of mega caps (completed sessions only)."""
    now = datetime.now(timezone.utc)
    df = yf.download(universe, period="1mo", interval="1d", progress=False, auto_adjust=False,
                     group_by="ticker", threads=True)
    best = None
    hourly_df = {}

    def _hourly(sym):
        if "df" not in hourly_df:
            hourly_df["df"] = yf.download(universe, period="1mo", interval="1h", progress=False,
                                          auto_adjust=False, group_by="ticker", threads=True)
        return hourly_df["df"][sym]["Close"]

    for s in universe:
        col = _completed(df[s]["Close"].dropna(), market, now)
        col = _fill_gap(col, market, now, lambda s=s: _hourly(s))
        if len(col) < 2:
            continue
        row = _from_closes([float(c) for c in col.tolist()], col.index[-1].isoformat())
        if best is None or abs(row["change_pct"]) > abs(best[1]["change_pct"]):
            best = (s, row)
    if best is None:
        raise RuntimeError("no top-mover data")
    sym, row = best
    return {**row, "symbol": sym, "ticker": sym, "top_mover": True,
            "expected_session": market_state(market, now)[1]}


def _yahoo_crypto(symbol: str) -> dict:
    """Fallback when CoinGecko rate-limits: same coin from Yahoo (e.g. SOL-USD), with the change
    measured over the last 24 hours (hourly bars) so it matches CoinGecko's 24h figure."""
    hourly = yf.Ticker(symbol).history(period="3d", interval="1h")["Close"].dropna()
    daily = yf.Ticker(symbol).history(period="1mo", interval="1d")["Close"].dropna()
    if len(hourly) < 25 or len(daily) < 8:
        raise RuntimeError(f"Yahoo returned too little crypto history for {symbol}")
    price, ref = float(hourly.iloc[-1]), float(hourly.iloc[-25])
    closes = [float(c) for c in daily.tolist()]
    return {
        "price": price,
        "change_pct": (price / ref - 1) * 100,
        "spark": (closes[:-1] + [price])[-SPARK_POINTS:],
        "week_ago": closes[-8],
        "as_of": hourly.index[-1].isoformat(),
        "always_live": True,
        "fallback": f"yahoo:{symbol}",
    }


def _fetch_asset(asset_id: str, spec: dict, markets: dict) -> dict:
    market = markets.get(spec.get("market", ""))
    if spec["source"] == "top_mover":
        print(f"[fetch] {asset_id}: top mover across {len(spec['universe'])} mega caps")
        return _top_mover(spec["universe"], market)
    print(f"[fetch] {asset_id} ({spec['source']}:{spec['symbol']})")
    if spec["source"] == "yahoo":
        row = _yahoo(spec["symbol"], market)
        if spec.get("live"):
            row["live"] = True
    else:
        try:
            row = _coingecko(spec["symbol"])
        except Exception as e:  # noqa: BLE001  (429s that outlast the retries)
            if not spec.get("yahoo_fallback"):
                raise
            print(f"[fetch] {asset_id}: CoinGecko failed ({type(e).__name__}); using Yahoo {spec['yahoo_fallback']}")
            row = _yahoo_crypto(spec["yahoo_fallback"])
    return {"symbol": spec["symbol"], "ticker": spec["ticker"], **row}


def get_asset(asset_id: str, cfg: dict, date: str, root: Path, refresh: bool, weekly: bool = False) -> dict:
    spec = cfg["assets"][asset_id]
    path = root / "data" / date / "_assets" / f"{asset_id}.json"
    if path.exists() and not refresh:
        row = json.loads(path.read_text())
    else:
        row = _fetch_asset(asset_id, spec, cfg.get("markets", {}))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row, indent=2))
    # "stale" = the market missed a session it should have had by now (e.g. a holiday).
    # Live/24h assets are never stale. Old cached rows without expected_session use the run date.
    if row.get("always_live") or row.get("live"):
        stale = False
    else:
        stale = row["as_of"][:10] < (row.get("expected_session") or date)
    out = {"id": asset_id, "unit": spec["unit"], "decimals": spec["decimals"], "source": spec["source"],
           "stale": stale, **row}
    if weekly:  # week-in-review: change vs ~one week ago; "last close" no longer applies
        ref = row.get("week_ago") or row["spark"][0]
        out.update(change_pct=(row["price"] / ref - 1) * 100, stale=False, period="week")
    return out


def fetch_set(lang: str, set_id: str, asset_ids: list[str], cfg: dict, date: str, root: Path,
              refresh: bool = False, refreshed: set | None = None, weekly: bool = False) -> dict:
    """refreshed: asset ids already re-fetched in this run (so --refresh fetches each once)."""
    refreshed = refreshed if refreshed is not None else set()
    assets = []
    for aid in asset_ids:
        assets.append(get_asset(aid, cfg, date, root, refresh and aid not in refreshed, weekly))
        refreshed.add(aid)
    data = {"date": date, "lang": lang, "set": set_id,
            "fetched_at": datetime.now(timezone.utc).isoformat(), "assets": assets}
    path = root / "data" / date / lang / f"{set_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    return data
