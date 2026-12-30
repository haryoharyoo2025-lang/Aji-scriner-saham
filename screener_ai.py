import os
import json
import math
import time
import datetime as dt
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import yfinance as yf

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("aji-screener")

EMITEN_CADANGAN = [
    "AADI","AALI","ADMF","ADMR","ADRO","AGII","AGRO","AKRA","ALII","AMMN","AMRT","ANJT","ANTM","APIC","ARCI","ARTO","ASGR","ASII","ASLI","ASSA","AUTO","AVIA","AYAM","BACH","BANK","BBCA","BBHI","BBKP","BBNI","BBRI","BBRM","BBSI","BBTN","BBYB","BDMN","BEEF","BELI","BEST","BFIN","BIPI","BJBR","BJTM","BKSL","BLES","BMRI","BMSR","BMTR","BNBA","BNBR","BNII","BNLI","BREN","BRIS","BRMS","BRPT","BSDE","BSIM","BSML","BTEL","BTPS","BUDI","BULL","BUMI","BUVA","BVIC","BWPT","BYAN","CDIA","CINT","CITA","CLEO","CMRY","CTBN","CTRA","CUAN","DATA","DCII","DEWA","DGNS","DKFT","DMAS","DOID","DOOH","DRMA","DSFI","DSNG","DSSA","DVLA","DYAN","ELSA","EMMI","EMTK","ENRG","ERAA","ESSA","EXCL","FISH","FORE","FORU","FPNI","FUTR","GDST","GEMS","GOTO","HEAL","HOKI","HRTA","HRUM","ICBP","INCO","INDF","INDY","INKP","ISAT","ITMG","JPFA","KBLI","KLBF","MAPI","MBMA","MDKA","MEDC","MIKA","MINA","MTEL","MYOR","NCKL","NRCA","PGAS","POWR","PTBA","PWON","RAJA","RATU","SCMA","SIDO","SILO","SMDR","SMGR","SMRA","SRTG","SSIA","TINS","TKIM","TLKM","TOBA","TOWR","TPIA","TRGU","TSPC","ULTJ","UNTR","UNVR","VICO","WANG","WIFI","WINS"
]
PERIOD = "1y"
MAX_FUNDAMENTALS = 900
BATCH_SIZE = 60
EOD_MODE = os.getenv("AJI_EOD_MODE", "0") == "1"


def safe_num(value, default=0.0):
    try:
        if value is None or pd.isna(value):
            return default
        value = float(value)
        return value if math.isfinite(value) else default
    except (TypeError, ValueError):
        return default


def load_symbols():
    symbols = set(EMITEN_CADANGAN)
    try:
        with open("daftar_emiten.txt", encoding="utf-8") as f:
            for token in f.read().replace(",", " ").split():
                code = token.strip().upper()
                if len(code) == 4 and code.isalpha():
                    symbols.add(code)
    except OSError as exc:
        LOG.warning("Daftar emiten tidak terbaca: %s", exc)
    return sorted(symbols)


def rsi_series(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = gain / loss.replace(0, np.nan)
    result = 100 - (100 / (1 + rs))
    result = result.mask((loss == 0) & (gain > 0), 100)
    result = result.mask((gain == 0) & (loss > 0), 0)
    return result.fillna(50)


def calc_adx(high, low, close, period=14):
    up = high.diff()
    down = -low.diff()
    plus_dm = up.where((up > down) & (up > 0), 0.0)
    minus_dm = down.where((down > up) & (down > 0), 0.0)
    tr = pd.concat([(high - low), (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / period, adjust=False, min_periods=period).mean() / atr.replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1 / period, adjust=False, min_periods=period).mean() / atr.replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    return adx.fillna(0), plus_di.fillna(0), minus_di.fillna(0), atr.fillna(0)


def money_flow(close, high, low, volume, window=20):
    spread = (high - low).replace(0, np.nan)
    multiplier = (((close - low) - (high - close)) / spread).fillna(0)
    mfv = multiplier * volume
    denominator = volume.rolling(window).sum().replace(0, np.nan)
    cmf = mfv.rolling(window).sum() / denominator
    return cmf.fillna(0), multiplier


def technical_analysis(df, benchmark_return=0.0):
    close, high, low, volume = df["Close"], df["High"], df["Low"], df["Volume"].fillna(0)
    price = safe_num(close.iloc[-1])
    ema20s = close.ewm(span=20, adjust=False).mean()
    ema50s = close.ewm(span=50, adjust=False).mean()
    ema200s = close.ewm(span=200, adjust=False).mean()
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    rsi = safe_num(rsi_series(close).iloc[-1], 50)
    macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    macd_signal = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = safe_num((macd_line - macd_signal).iloc[-1])
    adx_s, plus_di_s, minus_di_s, atr_s = calc_adx(high, low, close)
    adx, plus_di, minus_di = safe_num(adx_s.iloc[-1]), safe_num(plus_di_s.iloc[-1]), safe_num(minus_di_s.iloc[-1])
    cmf_s, multiplier = money_flow(close, high, low, volume)
    cmf = safe_num(cmf_s.iloc[-1])
    # Bandingkan volume sesi terakhir dengan 20 sesi SEBELUMNYA.
    # Jangan masukkan volume sesi berjalan ke dalam rata-rata pembanding.
    avg_vol = safe_num(volume.iloc[:-1].tail(20).mean()) if len(volume) >= 21 else 0
    vol_ratio = safe_num(volume.iloc[-1] / avg_vol) if avg_vol > 0 else 0
    change_1d = (price / safe_num(close.iloc[-2]) - 1) * 100 if len(close) > 1 and safe_num(close.iloc[-2]) else 0
    obv = (np.sign(close.diff()).fillna(0) * volume).cumsum()
    obv_up = len(obv) > 5 and safe_num(obv.iloc[-1]) > safe_num(obv.iloc[-6])
    obv_down = len(obv) > 5 and safe_num(obv.iloc[-1]) < safe_num(obv.iloc[-6])
    ad_line = (multiplier * volume).cumsum()
    ad_up = len(ad_line) > 20 and safe_num(ad_line.iloc[-1]) > safe_num(ad_line.iloc[-21])
    ad_down = len(ad_line) > 20 and safe_num(ad_line.iloc[-1]) < safe_num(ad_line.iloc[-21])
    obv_change = ((safe_num(obv.iloc[-1]) - safe_num(obv.iloc[-21])) / max(abs(safe_num(obv.iloc[-21])), 1.0) * 100) if len(obv) > 20 else 0.0
    ad_change = ((safe_num(ad_line.iloc[-1]) - safe_num(ad_line.iloc[-21])) / max(abs(safe_num(ad_line.iloc[-21])), 1.0) * 100) if len(ad_line) > 20 else 0.0
    cmf_prev = safe_num(cmf_s.iloc[-6]) if len(cmf_s) > 5 else cmf
    cmf_rising = cmf > cmf_prev
    cmf_falling = cmf < cmf_prev
    accumulation_points = int(cmf > 0.05) + int(obv_up) + int(ad_up) + int(vol_ratio >= 1.2 and change_1d > 0) + int(cmf_rising)
    distribution_points = int(cmf < -0.05) + int(obv_down) + int(ad_down) + int(vol_ratio >= 1.2 and change_1d < 0) + int(cmf_falling)
    accumulation_strength = min(100, max(10, 10 + accumulation_points * 18))
    distribution_strength = min(100, max(10, 10 + distribution_points * 18))
    if accumulation_points >= 4 and accumulation_points > distribution_points:
        flow_signal = 'AKUMULASI KUAT'
    elif accumulation_points >= 3 and accumulation_points > distribution_points:
        flow_signal = 'INDIKASI AKUMULASI'
    elif distribution_points >= 4 and distribution_points > accumulation_points:
        flow_signal = 'DISTRIBUSI KUAT'
    elif distribution_points >= 3 and distribution_points > accumulation_points:
        flow_signal = 'INDIKASI DISTRIBUSI'
    else:
        flow_signal = 'NETRAL'
    atr = safe_num(atr_s.iloc[-1])
    atr_pct = (atr / price * 100) if price else 0
    returns = close.pct_change().dropna()
    volatility = safe_num(returns.tail(60).std() * math.sqrt(252) * 100)
    change_1m = (price / safe_num(close.iloc[-22]) - 1) * 100 if len(close) > 22 and safe_num(close.iloc[-22]) else 0
    change_3m = (price / safe_num(close.iloc[-64]) - 1) * 100 if len(close) > 64 and safe_num(close.iloc[-64]) else 0
    rs_1m = change_1m - benchmark_return

    upper = safe_num((sma20 + 2 * std20).iloc[-1])
    lower = safe_num((sma20 - 2 * std20).iloc[-1])
    support = safe_num(low.tail(20).min())
    resistance = safe_num(high.tail(20).max())
    support_60 = safe_num(low.tail(60).min())
    resistance_60 = safe_num(high.tail(60).max())
    stoch_low = low.rolling(14).min()
    stoch_high = high.rolling(14).max()
    stoch = safe_num(((close - stoch_low) / (stoch_high - stoch_low).replace(0, np.nan) * 100).iloc[-1], 50)

    score = 50
    notes = []
    if price > safe_num(ema20s.iloc[-1]) > safe_num(ema50s.iloc[-1]):
        score += 13; notes.append("Tren naik: harga di atas EMA20 dan EMA50")
    elif price > safe_num(ema20s.iloc[-1]):
        score += 6; notes.append("Harga berada di atas EMA20")
    else:
        score -= 9; notes.append("Harga di bawah EMA20")
    if len(close) >= 200 and price > safe_num(ema200s.iloc[-1]):
        score += 6; notes.append("Harga di atas EMA200")
    if macd_hist > 0:
        score += 8; notes.append("MACD bullish")
    else:
        score -= 4; notes.append("MACD bearish")
    if 50 <= rsi <= 68:
        score += 7
    elif rsi < 30:
        score += 3; notes.append("RSI oversold: potensi pantulan, perlu konfirmasi")
    elif rsi > 75:
        score -= 7; notes.append("RSI sangat tinggi")
    if adx >= 25:
        score += 6 if plus_di > minus_di else -6
        notes.append("ADX menunjukkan tren kuat")
    if cmf > 0.08:
        score += 6; notes.append("CMF positif: tekanan akumulasi")
    elif cmf < -0.08:
        score -= 6; notes.append("CMF negatif: tekanan distribusi")
    if vol_ratio >= 1.5 and change_1d > 0:
        score += 5; notes.append("Volume menguat saat harga naik")
    score = int(max(0, min(100, round(score))))

    # Risk levels are indicative; stops are kept below price and targets above price.
    sl_atr = price - 2.0 * atr if atr else price * 0.95
    sl_support = support - (0.5 * atr if atr else price * 0.01)
    stop_candidates = [v for v in (sl_atr, sl_support) if 0 < v < price]
    sl = max(stop_candidates) if stop_candidates else price * 0.95
    tp1 = price + 1.5 * atr if atr else (resistance if resistance > price else price * 1.05)
    tp2 = max(price + 3.0 * atr, resistance, resistance_60) if atr else max(resistance, resistance_60, price * 1.08)
    tp = tp2
    rr = (tp2 - price) / (price - sl) if price > sl and tp2 > price else 0
    candles = []
    for _, row in df.tail(90).iterrows():
        candles.append([round(safe_num(row["Open"]), 2), round(safe_num(row["High"]), 2),
                        round(safe_num(row["Low"]), 2), round(safe_num(row["Close"]), 2),
                        round(safe_num(ema20s.loc[row.name]), 2), row.name.strftime("%Y-%m-%d")])
    return {
        "harga": round(price, 2), "perubahan_persen": round(change_1d, 2),
        "return_1m": round(change_1m, 2), "return_3m": round(change_3m, 2),
        "relative_strength_1m": round(rs_1m, 2),
        "ema20": round(safe_num(ema20s.iloc[-1]), 2), "ema50": round(safe_num(ema50s.iloc[-1]), 2),
        "ema200": round(safe_num(ema200s.iloc[-1]), 2) if len(close) >= 200 else 0,
        "ema200_valid": bool(len(close) >= 200),
        "jumlah_sesi_harian": int(len(close)),
        "tanggal_data_teknikal": pd.Timestamp(df.index[-1]).strftime("%Y-%m-%d"),
        "rsi": round(rsi, 1), "macd": "Bullish" if macd_hist > 0 else "Bearish",
        "macd_hist": round(macd_hist, 4), "bb_upper": round(upper, 2), "bb_lower": round(lower, 2),
        "bb": f"{lower:,.0f} - {upper:,.0f}", "adx": round(adx, 1),
        "plus_di": round(plus_di, 1), "minus_di": round(minus_di, 1), "stochastic": round(stoch, 1),
        "cmf": round(cmf, 3), "obv_trend": "Naik" if obv_up else "Turun",
        "vol_ratio": round(vol_ratio, 2), "atr": round(atr, 2), "atr_pct": round(atr_pct, 2),
        "volatilitas_tahunan": round(volatility, 2),
        "support": round(support, 2), "resistance": round(resistance, 2),
        "support_60": round(support_60, 2), "resistance_60": round(resistance_60, 2),
        "tp1": round(tp1, 2), "tp2": round(tp2, 2), "tp": round(tp, 2),
        "sl": round(sl, 2), "sl_atr": round(sl_atr, 2), "sl_support": round(sl_support, 2),
        "risk_reward": round(rr, 2), "obv_change_20d": round(obv_change, 2),
        "ad_change_20d": round(ad_change, 2), "ad_trend": "Naik" if ad_up else "Turun",
        "cmf_trend": "Menguat" if cmf_rising else "Melemah",
        "accumulation_score": accumulation_points, "distribution_score": distribution_points,
        "accumulation_strength": accumulation_strength, "distribution_strength": distribution_strength,
        "flow_signal": flow_signal,
        "skor_teknikal": score, "catatan_teknikal": notes[:6], "candles": candles
    }


def calculate_fair_value(data):
    """
    Estimasi konservatif berbasis median PER, PBV, dan Graham.
    debt_to_equity mengikuti format Yahoo Finance: angka persen (150 = 150%).
    Nilai 0 berarti data tidak cukup; bukan berarti saham bernilai nol.
    """
    sector = str(data.get("sektor") or "").lower()
    eps = safe_num(data.get("eps"))
    bvps = safe_num(data.get("bvps"))
    roe = safe_num(data.get("roe"))
    debt = safe_num(data.get("debt_to_equity"))

    is_financial = any(x in sector for x in ("financial", "bank"))
    is_cyclical = any(x in sector for x in ("energy", "basic materials", "materials", "mining"))
    is_property = any(x in sector for x in ("real estate", "properties", "property"))

    if is_financial:
        target_per, max_pbv, pbv_floor = 11.0, 2.0, 0.5
    elif is_cyclical:
        target_per, max_pbv, pbv_floor = 8.0, 1.5, 0.5
    elif is_property:
        target_per, max_pbv, pbv_floor = 9.0, 1.2, 0.5
    else:
        target_per, max_pbv, pbv_floor = 13.0, 2.5, 0.6

    candidates = []
    graham = 0.0
    pe_fair = 0.0
    pbv_fair = 0.0

    # PER hanya digunakan saat EPS positif. Hindari PER negatif/tidak bermakna.
    if eps > 0:
        pe_fair = eps * target_per
        candidates.append(pe_fair)

    # PBV berbasis ROE; jika ROE tidak tersedia, gunakan kelipatan konservatif.
    if bvps > 0:
        roe_multiple = roe / 10.0 if roe > 0 else pbv_floor
        pbv_multiple = min(max(roe_multiple, pbv_floor), max_pbv)
        pbv_fair = bvps * pbv_multiple
        candidates.append(pbv_fair)

    # Graham tidak dipakai untuk bank/lembaga keuangan.
    if not is_financial and eps > 0 and bvps > 0:
        graham = math.sqrt(22.5 * eps * bvps)
        candidates.append(graham)

    if not candidates:
        return 0.0, 0.0, 0.0, 0.0, "Data EPS/BVPS tidak cukup"

    fair = float(np.median(candidates))

    # Utang Yahoo dalam persen. Penalti hanya untuk non-keuangan.
    if not is_financial:
        if debt > 250:
            fair *= 0.75
        elif debt > 150:
            fair *= 0.85

    method_parts = ["PER sektor" if pe_fair else None,
                    "PBV berbasis ROE" if pbv_fair else None,
                    "Graham" if graham else None]
    method = "Median " + ", ".join(x for x in method_parts if x)
    if not is_financial and debt > 150:
        method += " · diskon utang"
    return fair, graham, pe_fair, pbv_fair, method


def fetch_fundamentals(code):
    try:
        info = yf.Ticker(f"{code}.JK").get_info()
        if not info:
            return {}
        def pct(key):
            return round(safe_num(info.get(key)) * 100, 2)
        eps = safe_num(info.get("trailingEps"))
        bvps = safe_num(info.get("bookValue"))
        roe = pct("returnOnEquity")
        roa = pct("returnOnAssets")
        pe = safe_num(info.get("trailingPE"))
        forward_pe = safe_num(info.get("forwardPE"))
        pbv = safe_num(info.get("priceToBook"))
        debt_equity = safe_num(info.get("debtToEquity"))
        current_ratio = safe_num(info.get("currentRatio"))
        margin = pct("profitMargins")
        operating_margin = pct("operatingMargins")
        revenue_growth = pct("revenueGrowth")
        earnings_growth = pct("earningsGrowth")
        dividend_yield = pct("dividendYield")
        market_cap = safe_num(info.get("marketCap"))
        fair, graham, pe_fair, pbv_fair, fair_method = calculate_fair_value({
            "sektor": info.get("sector") or info.get("industry") or "",
            "eps": eps, "bvps": bvps, "roe": roe,
            "debt_to_equity": debt_equity, "profit_margin": margin
        })
        return {
            "nama": info.get("shortName") or info.get("longName") or code,
            "sektor": info.get("sector") or info.get("industry") or "Tidak tersedia",
            "market_cap": int(market_cap) if market_cap else 0,
            "per": round(pe, 2), "forward_per": round(forward_pe, 2), "pbv": round(pbv, 2),
            "eps": round(eps, 2), "bvps": round(bvps, 2), "roe": roe, "roa": roa,
            "debt_to_equity": round(debt_equity, 2), "current_ratio": round(current_ratio, 2),
            "profit_margin": margin, "operating_margin": operating_margin,
            "revenue_growth": revenue_growth, "earnings_growth": earnings_growth,
            "dividend_yield": dividend_yield,
            "graham_value": round(graham, 2), "pe_value": round(pe_fair, 2),
            "pbv_value": round(pbv_fair, 2), "harga_wajar": round(fair, 2),
            "metode_harga_wajar": fair_method
        }
    except Exception as exc:
        LOG.debug("Fundamental %s gagal: %s", code, exc)
        return {}


def fundamental_score(f):
    score = 50
    notes = []
    roe, roa = f.get("roe", 0), f.get("roa", 0)
    margin, growth = f.get("profit_margin", 0), f.get("earnings_growth", 0)
    debt, cr = f.get("debt_to_equity", 0), f.get("current_ratio", 0)
    if roe >= 15: score += 12; notes.append("ROE kuat")
    elif roe > 8: score += 5
    elif roe and roe < 0: score -= 12; notes.append("ROE negatif")
    if roa >= 5: score += 5
    if margin >= 10: score += 7; notes.append("Margin laba sehat")
    elif margin < 0: score -= 8; notes.append("Margin laba negatif")
    if growth >= 15: score += 8; notes.append("Pertumbuhan laba tinggi")
    elif growth < -10: score -= 8; notes.append("Laba terkontraksi")
    if debt > 150: score -= 10; notes.append("Utang relatif tinggi")
    elif 0 < debt < 60: score += 5
    if cr >= 1.5: score += 5
    elif 0 < cr < 1: score -= 5; notes.append("Likuiditas perlu dicermati")
    return int(max(0, min(100, score))), notes


def valuation_score(price, fair):
    if price <= 0 or fair <= 0:
        return 45, 0, "Data valuasi tidak cukup"
    mos = (fair - price) / fair * 100
    if mos >= 35: score, label = 90, "Diskon besar terhadap estimasi nilai wajar"
    elif mos >= 20: score, label = 80, "Diskon terhadap estimasi nilai wajar"
    elif mos >= 10: score, label = 68, "Sedikit di bawah estimasi nilai wajar"
    elif mos >= -10: score, label = 55, "Dekat estimasi nilai wajar"
    elif mos >= -25: score, label = 35, "Premium terhadap estimasi nilai wajar"
    else: score, label = 20, "Premium tinggi terhadap estimasi nilai wajar"
    return score, round(mos, 1), label


def risk_score(t, f):
    risk = 0
    flags = []
    if t.get("volatilitas_tahunan", 0) > 65: risk += 25; flags.append("Volatilitas tinggi")
    elif t.get("volatilitas_tahunan", 0) > 40: risk += 12
    if t.get("atr_pct", 0) > 7: risk += 20; flags.append("ATR tinggi terhadap harga")
    if f.get("debt_to_equity", 0) > 200: risk += 20; flags.append("Rasio utang tinggi")
    if f.get("current_ratio", 0) and f["current_ratio"] < 1: risk += 12; flags.append("Current ratio di bawah 1")
    if f.get("profit_margin", 0) < 0: risk += 12; flags.append("Margin laba negatif")
    if t.get("risk_reward", 0) < 1.2: risk += 10; flags.append("Risk/reward kurang menarik")
    return min(100, risk), flags


def classify(total, risk):
    adjusted = total - max(0, risk - 35) * 0.25
    if adjusted >= 78 and risk < 55: return "STRONG BUY", round(adjusted)
    if adjusted >= 65 and risk < 70: return "BUY", round(adjusted)
    if adjusted >= 48: return "HOLD / WATCH", round(adjusted)
    return "AVOID", round(adjusted)


def get_download_frame(data, ticker):
    if data is None or data.empty:
        return pd.DataFrame()
    try:
        if isinstance(data.columns, pd.MultiIndex):
            if ticker in data.columns.get_level_values(0):
                frame = data[ticker].copy()
            elif ticker in data.columns.get_level_values(-1):
                frame = data.xs(ticker, axis=1, level=-1).copy()
            else:
                return pd.DataFrame()
        else:
            frame = data.copy()
        required = ["Open", "High", "Low", "Close", "Volume"]
        if not all(col in frame.columns for col in required):
            return pd.DataFrame()
        frame = frame[required].dropna(subset=["Close"])
        return frame[~frame.index.duplicated(keep="last")].sort_index()
    except Exception:
        return pd.DataFrame()



FUNDAMENTAL_CACHE_FILE = "fundamental_cache.json"
FUNDAMENTAL_CACHE_TTL_HOURS = 168


def load_fundamental_cache():
    try:
        with open(FUNDAMENTAL_CACHE_FILE, encoding="utf-8") as cache_file:
            payload = json.load(cache_file)
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError):
        return {}


def save_fundamental_cache(cache):
    temp_path = FUNDAMENTAL_CACHE_FILE + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as cache_file:
        json.dump(cache, cache_file, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    import os
    os.replace(temp_path, FUNDAMENTAL_CACHE_FILE)


def get_fundamentals_with_cache(codes):
    cache = load_fundamental_cache()
    now = dt.datetime.now(dt.timezone.utc)
    ttl = dt.timedelta(hours=FUNDAMENTAL_CACHE_TTL_HOURS)
    fundamentals = {}
    stale_codes = []
    for code in codes:
        entry = cache.get(code, {})
        try:
            saved_at = dt.datetime.fromisoformat(entry.get("cached_at", ""))
            fresh = now - saved_at < ttl
        except (TypeError, ValueError):
            fresh = False
        value = entry.get("data") if isinstance(entry, dict) else None
        if fresh and isinstance(value, dict) and value.get("harga_wajar", 0) > 0:
            fundamentals[code] = value
        else:
            stale_codes.append(code)

    LOG.info("Fundamental cache: %s valid, %s perlu diperbarui", len(fundamentals), len(stale_codes))
    refreshed = 0
    failed = 0
    # Batasi koneksi paralel agar tidak cepat terkena HTTP 429.
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(fetch_fundamentals, code): code for code in stale_codes}
        for future in as_completed(futures):
            code = futures[future]
            try:
                value = future.result()
            except Exception as exc:
                LOG.warning("Fundamental %s gagal: %s", code, exc)
                value = {}
            if isinstance(value, dict) and value.get("harga_wajar", 0) > 0:
                fundamentals[code] = value
                cache[code] = {"cached_at": now.isoformat(), "data": value}
                refreshed += 1
            else:
                failed += 1
                # Pertahankan data lama yang pernah berhasil, meskipun sudah kedaluwarsa.
                old = cache.get(code, {}).get("data", {})
                if isinstance(old, dict) and old.get("harga_wajar", 0) > 0:
                    fundamentals[code] = old
    save_fundamental_cache(cache)
    LOG.info("Fundamental selesai: %s diperbarui, %s gagal, %s tersedia termasuk cache lama",
             refreshed, failed, len(fundamentals))
    return fundamentals


def process_all():
    symbols = load_symbols()
    LOG.info("Mulai screener %s emiten", len(symbols))
    try:
        benchmark = yf.download("^JKSE", period=PERIOD, interval="1d", auto_adjust=True, progress=False)
        if isinstance(benchmark.columns, pd.MultiIndex):
            benchmark = benchmark.xs("^JKSE", axis=1, level=0)
        bench_close = benchmark["Close"].dropna()
        benchmark_candles = []
        for idx, bar in benchmark.tail(180).iterrows():
            benchmark_candles.append([round(safe_num(bar["Open"]),2),round(safe_num(bar["High"]),2),round(safe_num(bar["Low"]),2),round(safe_num(bar["Close"]),2),round(safe_num(benchmark["Close"].ewm(span=20,adjust=False).mean().loc[idx]),2),idx.strftime("%Y-%m-%d")])
        benchmark_return = (safe_num(bench_close.iloc[-1]) / safe_num(bench_close.iloc[-22]) - 1) * 100 if len(bench_close) > 22 else 0
    except Exception as exc:
        LOG.warning("Benchmark IHSG tidak tersedia: %s", exc)
        benchmark_return = 0
        benchmark_candles = []

    technical_rows = []
    now_wib = dt.datetime.now(dt.timezone.utc).astimezone(
        dt.timezone(dt.timedelta(hours=7))
    )
    for start in range(0, len(symbols), BATCH_SIZE):
        batch = symbols[start:start + BATCH_SIZE]
        try:
            bulk = yf.download([f"{s}.JK" for s in batch], period=PERIOD, interval="1d",
                               group_by="ticker", auto_adjust=True, threads=True, progress=False)
        except Exception as exc:
            LOG.warning("Batch gagal: %s", exc)
            continue
        try:
            intraday_bulk = yf.download([f"{s}.JK" for s in batch], period="7d", interval="1m",
                                        group_by="ticker", auto_adjust=True, threads=True, progress=False)
        except Exception as exc:
            LOG.warning("Data intraday batch gagal: %s", exc)
            intraday_bulk = pd.DataFrame()

        for code in batch:
            frame = get_download_frame(bulk, f"{code}.JK")
            if len(frame) < 60:
                continue
            # Sebelum penutupan, candle harian hari ini masih berjalan.
            # Keluarkan agar EMA/RSI/MACD/MA dan sinyal harian hanya memakai
            # candle harian yang sudah selesai.
            last_daily_day = pd.Timestamp(frame.index[-1])
            if last_daily_day.tzinfo is not None:
                last_daily_day = last_daily_day.tz_convert("Asia/Jakarta")
            if (last_daily_day.date() == now_wib.date()
                    and now_wib.time() < dt.time(16, 15)):
                frame = frame.iloc[:-1]
            if len(frame) < 60:
                continue
            try:
                t = technical_analysis(frame, benchmark_return)
                if t["harga"] <= 0:
                    continue
                intraday = get_download_frame(intraday_bulk, f"{code}.JK")
                # Jika data 1 menit kosong, coba pengambilan per-ticker pada 1m, 5m, lalu 15m.
                if intraday.empty:
                    for fallback_interval in ("1m", "5m", "15m"):
                        try:
                            fallback_period = "7d" if fallback_interval == "1m" else "60d"
                            fallback_raw = yf.Ticker(f"{code}.JK").history(
                                period=fallback_period, interval=fallback_interval,
                                auto_adjust=True, actions=False
                            )
                            intraday = get_download_frame(fallback_raw, f"{code}.JK")
                            if not intraday.empty:
                                LOG.info("Intraday %s fallback %s: %s bar",
                                         code, fallback_interval, len(intraday))
                                break
                        except Exception as fallback_exc:
                            LOG.debug("Fallback intraday %s %s gagal: %s",
                                      code, fallback_interval, fallback_exc)
                intraday_candles = []
                if not intraday.empty:
                    intraday_ema = intraday["Close"].ewm(span=20, adjust=False).mean()
                    for intraday_idx, intraday_bar in intraday.tail(240).iterrows():
                        stamp = pd.Timestamp(intraday_idx)
                        if stamp.tzinfo is not None:
                            stamp = stamp.tz_convert("Asia/Jakarta")
                        intraday_candles.append([
                            round(safe_num(intraday_bar["Open"]), 2),
                            round(safe_num(intraday_bar["High"]), 2),
                            round(safe_num(intraday_bar["Low"]), 2),
                            round(safe_num(intraday_bar["Close"]), 2),
                            round(safe_num(intraday_ema.loc[intraday_idx]), 2),
                            stamp.strftime("%d %b %H:%M")
                        ])
                t["intraday_candles"] = intraday_candles
                quote_time = ""
                if not intraday.empty:
                    live_price = safe_num(intraday["Close"].iloc[-1])
                    quote_index = pd.Timestamp(intraday.index[-1])
                    if quote_index.tzinfo is not None:
                        quote_day = quote_index.tz_convert("Asia/Jakarta").date()
                    else:
                        quote_day = quote_index.date()
                    daily_days = []
                    for daily_index in frame.index:
                        daily_ts = pd.Timestamp(daily_index)
                        if daily_ts.tzinfo is not None:
                            daily_day = daily_ts.tz_convert("Asia/Jakarta").date()
                        else:
                            daily_day = daily_ts.date()
                        daily_days.append(daily_day)
                    prior_daily = [i for i, day in enumerate(daily_days) if day < quote_day]
                    previous_close = safe_num(frame["Close"].iloc[prior_daily[-1]]) if prior_daily else 0
                    if live_price > 0:
                        # Harga intraday disimpan terpisah sebagai referensi.
                        # Jangan campur harga 1 menit dengan indikator harian.
                        t["harga_intraday"] = round(live_price, 2)
                        quote_index = intraday.index[-1]
                        if getattr(quote_index, "tzinfo", None) is not None:
                            quote_index = quote_index.tz_convert("Asia/Jakarta")
                        quote_time = quote_index.strftime("%d %b %Y, %H:%M WIB")
                        t["tanggal_quote_intraday"] = quote_index.strftime("%Y-%m-%d")
                t["waktu_harga"] = quote_time or "Intraday tidak tersedia"
                t["jenis_harga"] = "Penutupan harian selesai (dasar screener teknikal)"
                t["harga_screener"] = t["harga"]
                is_watch = code in EMITEN_CADANGAN
                if not is_watch and t["harga"] <= 50 and safe_num(frame["Volume"].tail(20).mean()) < 10000:
                    continue
                technical_rows.append({"ticker": code, "is_watchlist": is_watch, **t})
            except Exception as exc:
                LOG.debug("Teknikal %s gagal: %s", code, exc)

    technical_rows.sort(key=lambda x: (x["is_watchlist"], x["skor_teknikal"]), reverse=True)
    selected = technical_rows[:MAX_FUNDAMENTALS]
    selected_codes = {x["ticker"] for x in selected}
    selected.extend(x for x in technical_rows[MAX_FUNDAMENTALS:] if x["is_watchlist"] and x["ticker"] not in selected_codes)

    fundamentals = get_fundamentals_with_cache([row["ticker"] for row in selected])

    results = []
    for row in selected:
        code = row["ticker"]
        f = fundamentals.get(code, {})
        fscore, fnotes = fundamental_score(f)
        vscore, mos, vlabel = valuation_score(row["harga"], f.get("harga_wajar", 0))
        rscore, risk_flags = risk_score(row, f)
        tscore = row["skor_teknikal"]
        total = round(tscore * 0.35 + fscore * 0.30 + vscore * 0.25 + (100 - rscore) * 0.10)
        signal, final_score = classify(total, rscore)
        fair = f.get("harga_wajar", 0)
        results.append({
            **row,
            "nama": f.get("nama", code), "sektor": f.get("sektor", "Tidak tersedia"),
            "market_cap": f.get("market_cap", 0), "per": f.get("per", 0),
            "forward_per": f.get("forward_per", 0), "pbv": f.get("pbv", 0),
            "eps": f.get("eps", 0), "bvps": f.get("bvps", 0), "roe": f.get("roe", 0),
            "roa": f.get("roa", 0), "debt_to_equity": f.get("debt_to_equity", 0),
            "current_ratio": f.get("current_ratio", 0), "profit_margin": f.get("profit_margin", 0),
            "operating_margin": f.get("operating_margin", 0), "revenue_growth": f.get("revenue_growth", 0),
            "earnings_growth": f.get("earnings_growth", 0), "dividend_yield": f.get("dividend_yield", 0),
            "graham_value": f.get("graham_value", 0), "pe_value": f.get("pe_value", 0),
            "pbv_value": f.get("pbv_value", 0), "harga_wajar": fair,
            "metode_harga_wajar": f.get("metode_harga_wajar", "Data tidak cukup"),
            "mos": mos, "status_valuasi": vlabel, "skor_fundamental": fscore,
            "skor_valuasi": vscore, "skor_risiko": rscore, "skor_ai": final_score,
            "sinyal": signal, "risk_flags": risk_flags,
            "catatan_fundamental": fnotes, "catatan_valuasi": vlabel,
            "alasan_singkat": " | ".join((row["catatan_teknikal"][:2] + fnotes[:2] + risk_flags[:1])) or "Data indikator terbatas",
            "analisa_lengkap": "Teknikal: " + "; ".join(row["catatan_teknikal"]) +
                ". Fundamental: " + ("; ".join(fnotes) if fnotes else "Data fundamental terbatas") +
                ". Valuasi: " + vlabel + ". Risiko: " + ("; ".join(risk_flags) if risk_flags else "Tidak ada flag risiko utama yang terdeteksi") + ".",
        })

    results.sort(key=lambda x: (x["skor_ai"], x["skor_teknikal"]), reverse=True)
    now = dt.datetime.now(dt.timezone.utc).astimezone(dt.timezone(dt.timedelta(hours=7)))
    output = {
        "schema_version": 3,
        "last_updated": now.strftime("%d %b %Y, %H:%M WIB"),
        "market_data_mode": "Sinyal teknikal dihitung dari candle harian yang sudah selesai; harga intraday ditampilkan terpisah bila tersedia",
        "generated_at": now.isoformat(),
        "benchmark": "IHSG",
        "benchmark_return_1m": round(benchmark_return, 2),
        "benchmark_price": round(safe_num(bench_close.iloc[-1]),2) if "bench_close" in locals() and len(bench_close) else 0,
        "benchmark_change_1d": round((safe_num(bench_close.iloc[-1])/safe_num(bench_close.iloc[-2])-1)*100,2) if "bench_close" in locals() and len(bench_close)>1 and safe_num(bench_close.iloc[-2]) else 0,
        "benchmark_candles": benchmark_candles,
        "total_emiten": len(results),
        "data": results,
        "disclaimer": "Skor berbasis aturan dan data pihak ketiga, bukan prediksi atau rekomendasi investasi. Periksa laporan keuangan dan keterbukaan informasi terbaru."
    }
    with open("data_screener.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    LOG.info("Selesai: %s emiten tersimpan", len(results))


if __name__ == "__main__":
    process_all()
