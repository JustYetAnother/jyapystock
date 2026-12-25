"""
NASDAQ support for jyapystock.
Provides helper functions to fetch live and historical prices from Nasdaq's public API.
"""
from curl_cffi import requests
import logging
from datetime import datetime
from typing import Optional, Union
from dateutil.parser import parse

# Standard naming convention for library loggers
logger = logging.getLogger(__name__)

# Nasdaq's CDN drops clients whose TLS fingerprint isn't a real browser's,
# so impersonate Chrome (UA/encoding headers are then set by curl_cffi).
IMPERSONATE = "chrome"

_ASSET_CLASSES = ("stocks", "etf")

# symbol -> asset class that last returned data, so repeat lookups skip the
# request for the wrong class (e.g. SPY is an ETF; "stocks" would be a wasted call).
_asset_class_cache: dict = {}


def _asset_class_order(symbol: str, asset_class: Optional[str] = None) -> list:
    """Return the asset classes to try, in order.

    An explicit ``asset_class`` ("stocks" or "etf") is tried alone. Otherwise the
    class that worked last time for this symbol goes first, then the other one.
    """
    if asset_class is not None:
        if asset_class not in _ASSET_CLASSES:
            raise ValueError(f"asset_class must be one of {_ASSET_CLASSES} or None, got {asset_class!r}")
        return [asset_class]
    cached = _asset_class_cache.get(symbol.upper())
    if cached:
        return [cached] + [c for c in _ASSET_CLASSES if c != cached]
    return list(_ASSET_CLASSES)


def _remember_asset_class(symbol: str, asset_class: str) -> None:
    _asset_class_cache[symbol.upper()] = asset_class


def get_nasdaq_live_price(symbol: str, country: str, asset_class: Optional[str] = None) -> Optional[dict]:
    """
    Returns a dict with 'timestamp', 'price', and 'change_percent', or None if not available.

    ``asset_class`` may be "stocks" or "etf" to query only that class; when None both
    are tried, starting with the class that worked last time for this symbol.
    """
    if country != "usa":
        return None  # NASDAQ support only for USA
    headers =  {
                    'Accept': 'application/json, text/plain, */*',
                    'DNT': "1",
                    'Origin': 'https://www.nasdaq.com/',
                    'Sec-Fetch-Mode': 'cors',
                }
    for ac in _asset_class_order(symbol, asset_class):
        url = f"https://api.nasdaq.com/api/quote/{symbol}/info?assetclass={ac}"
        try:
            get_response = requests.get(url, headers=headers, timeout=10, impersonate=IMPERSONATE)
            if get_response and get_response.status_code == 200:
                json_data = get_response.json()
                if 'data' in json_data and json_data['data']:
                    data_block = json_data['data']
                    # Prefer secondaryData lastSalePrice if present
                    sec = data_block.get('secondaryData')
                    if sec and sec.get('lastSalePrice'):
                        try:
                            price = float(sec['lastSalePrice'].replace('$', '').replace(',', ''))
                            # Try to get change percent from secondaryData
                            change_str = sec.get('change', '0')
                            change_percent = float(change_str) if change_str else 0.0
                            _remember_asset_class(symbol, ac)
                            return {
                                "timestamp": sec.get('lastTradeTimestamp', ''),
                                "price": price,
                                "change_percent": round(change_percent, 2)
                            }
                        except Exception:
                            pass

                    prim = data_block.get('primaryData')
                    if prim and prim.get('lastSalePrice'):
                        try:
                            price = float(prim['lastSalePrice'].replace('$', '').replace(',', ''))
                            # Try to get change percent from primaryData
                            change_str = prim.get('change', '0')
                            change_percent = float(change_str) if change_str else 0.0
                            _remember_asset_class(symbol, ac)
                            return {
                                "timestamp": prim.get('lastTradeTimestamp', ''),
                                "price": price,
                                "change_percent": round(change_percent, 2)
                            }
                        except Exception:
                            logger.error(f"Error parsing price for {symbol} from primaryData: {prim.get('lastSalePrice')}")
            else:
                logger.error(f"Failed to fetch live price for {symbol} from NASDAQ API. Status code: {get_response.status_code}")
        except Exception as e:
            logger.error(f"Exception occurred while fetching live price for {symbol} from NASDAQ API: {str(e)}")
    return None


def get_nasdaq_historical_prices(symbol: str, start: Union[str, datetime], end: Union[str, datetime], country: str, asset_class: Optional[str] = None) -> Optional[list]:
    """
    Returns a list of records with Open/High/Low/Close/Volume or None if not found.

    ``asset_class`` may be "stocks" or "etf" to query only that class; when None both
    are tried, starting with the class that worked last time for this symbol.
    """
    if country != "usa":
        return None  # NASDAQ support only for USA
    # Normalize start/end to datetime if they are strings
    try:
        if isinstance(start, str):
            start = parse(start)
        if isinstance(end, str):
            end = parse(end)
    except Exception:
        # If parsing fails, leave as-is and let later formatting raise if necessary
        pass
    headers = {
                'Content-Type': "application/x-www-form-urlencoded",
                'Accept': "application/json, text/plain, */*",
                'Origin': "https://www.nasdaq.com",
                'Accept-Language': 'en-US,en;q=0.9',
                'cache-control': "no-cache",
                'Referer': 'https://www.nasdaq.com/'
            }

    for ac in _asset_class_order(symbol, asset_class):
        url = (f"https://api.nasdaq.com/api/quote/{symbol}/historical?assetclass={ac}"
               f"&fromdate={start.strftime('%Y-%m-%d')}&limit=9999&todate={end.strftime('%Y-%m-%d')}")
        try:
            get_response = requests.get(url, headers=headers, timeout=10, impersonate=IMPERSONATE)
            if get_response and get_response.status_code == 200:
                json_data = get_response.json()
                if 'data' in json_data and json_data['data'] and 'tradesTable' in json_data['data']:
                    rows = json_data['data']['tradesTable']['rows']
                    if not rows:
                        logger.error(f"No historical data found for {symbol} from {start} to {end} in NASDAQ API response {json_data}.")
                        continue
                    records = []
                    for row in rows:
                        try:
                            cdate = datetime.strptime(row.get('date', ''), '%m/%d/%Y').date()
                            close = get_float_or_none_from_string(row.get('close'))
                            open_v = get_float_or_none_from_string(row.get('open'))
                            high = get_float_or_none_from_string(row.get('high'))
                            low = get_float_or_none_from_string(row.get('low'))
                            vol_raw = row.get('volume')
                            volume = None
                            if vol_raw:
                                try:
                                    volume = int(str(vol_raw).replace(',', '').strip())
                                except Exception:
                                    volume = None

                            records.append({
                                'date': str(cdate),
                                'open': open_v,
                                'high': high,
                                'low': low,
                                'close': close,
                                'volume': volume
                            })
                        except Exception:
                            logger.error(f"Error parsing historical price record for {symbol}: {row}")

                    _remember_asset_class(symbol, ac)
                    return records
                else:
                    logger.error(f"No historical data found for {symbol} from {start} to {end} in NASDAQ API response {json_data}.")
            else:
                logger.error(f"Failed to fetch historical prices for {symbol} from NASDAQ API. Status code: {get_response.status_code}")
        except Exception as e:
            logger.error(f"Exception occurred while fetching historical prices for {symbol} from NASDAQ API: {str(e)}")

    return None
    
def get_float_or_none_from_string(input):
    if input != None and input != '':
        try:
            input = input.replace(',', '')
            input = input.replace('$', '')
            input = input.strip()
            res = float(input)
            return res
        except Exception as e:
            logger.error(f"Error converting string to float: '{input}' - {str(e)}")
    return None
