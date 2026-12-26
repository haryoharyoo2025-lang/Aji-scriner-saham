import json
import math
import time
import urllib.request
import datetime
import yfinance as yf
import pandas as pd

EMITEN_CADANGAN = [
    "AADI", "AALI", "ADMF", "ADMR", "ADRO", "AGII", "AGRO", "AKRA", "ALII",
    "AMMN", "AMRT", "ANJT", "ANTM", "APIC", "ARCI", "ARTO", "ASGR", "ASII",
    "ASLI", "ASSA", "AUTO", "AVIA", "AYAM", "BACH", "BANK", "BBCA", "BBHI",
    "BBKP", "BBNI", "BBRI", "BBRM", "BBSI", "BBTN", "BBYB", "BDMN", "BEEF",
    "BELI", "BEST", "BFIN", "BIPI", "BJBR", "BJTM", "BKSL", "BLES", "BMRI",
    "BMSR", "BMTR", "BNBA", "BNBR", "BNII", "BNLI", "BREN", "BRIS", "BRMS",
    "BRPT", "BSDE", "BSIM", "BSML", "BTEL", "BTPS", "BUDI", "BULL", "BUMI",
    "BUVA", "BVIC", "BWPT", "BYAN", "CDIA", "CINT", "CITA", "CLEO", "CMRY",
    "CTBN", "CTRA", "CUAN", "DATA", "DCII", "DEWA", "DGNS", "DKFT", "DMAS",
    "DOID", "DOOH", "DRMA", "DSFI", "DSNG", "DSSA", "DVLA", "DYAN", "ELSA",
    "EMMI", "EMTK", "ENRG", "ERAA", "ESSA", "EXCL", "FISH", "FORE", "FORU",
    "FPNI", "FUTR", "GDST", "GEMS", "GOTO", "HEAL", "HOKI", "HRTA", "HRUM",
    "ICBP", "INCO", "INDF", "INDY", "INKP", "ISAT", "ITMG", "JPFA", "KBLI",
    "KLBF", "MAPI", "MBMA", "MDKA", "MEDC", "MIKA", "MINA", "MTEL", "MYOR",
    "NCKL", "NRCA", "PGAS", "POWR", "PTBA", "PWON", "RAJA", "RATU", "SCMA",
    "SIDO", "SILO", "SMDR", "SMGR", "SMRA", "SRTG", "SSIA", "TINS", "TKIM",
    "TLKM", "TOBA", "TOWR", "TPIA", "TRGU", "TSPC", "ULTJ", "UNTR", "UNVR",
    "VICO", "WANG", "WIFI", "WINS"
]

def ambil_semua_emiten_bei():
    semua_kode = set(EMITEN_CADANGAN)
    sumber_url = [
        "https://githubusercontent.com",
        "https://githubusercontent.com"
    ]
    for url in sumber_url:
        try:
            req = urllib.request.urlopen(url, timeout=15)
            lines = req.read().decode("utf-8").splitlines()
            for line in lines[1:]:
                kolom = line.split(",")[0].strip().strip('"').upper()
                if len(kolom) == 4 and kolom.isalpha():
                    semua_kode.add(kolom)
            if len(semua_kode) > 500:
                break
        except Exception:
            pass
    return sorted(list(semua_kode))

def buat_analisis_ai(harga, ema20, ema50, rsi, vol_ratio, mos):
    catatan = []
    skor = 50
    if harga > ema20 and ema20 > ema50:
        catatan.append("Uptrend kuat di atas EMA20 & EMA50.")
        skor += 15
    elif harga > ema20:
        catatan.append("Rebound jangka pendek di atas EMA20.")
        skor += 10
    else:
        catatan.append("Tekanan jual masih mendominasi di bawah EMA20.")
        skor -= 10

    if rsi < 30:
        catatan.append("RSI area jenuh jual (oversold).")
        skor += 10
    elif rsi > 70:
        catatan.append("RSI area jenuh beli (overbought).")
        skor -= 5
    else:
        catatan.append("Momentum bullish sehat.")
        skor += 5

    if vol_ratio >= 1.5:
        catatan.append(f"Lonjakan volume {vol_ratio}x rata-rata.")
        skor += 15

    if mos > 15:
        catatan.append(f"Valuasi murah (Undervalued, MoS {mos}%).")
        skor += 15
    elif mos < -15:
        catatan.append("Valuasi tergolong premium (Overvalued).")
        skor -= 10

    if skor >= 75:
        sinyal = "STRONG BUY"
    elif skor >= 60:
        sinyal = "BUY"
    elif skor >= 45:
        sinyal = "HOLD / NEUTRAL"
    else:
        sinyal = "SELL / AVOID"

    return sinyal, min(max(skor, 10), 99), " ".join(catatan[:2]), " ".join(catatan)

def cek_akumulasi_distribusi(close, high, low, vol):
    rentang = (high - low).replace(0, 1)
    mf_multiplier = ((close - low) - (high - close)) / rentang
    mf_volume = mf_multiplier * vol
    cmf_10 = float(mf_volume.tail(10).sum() / vol.tail(10).sum()) if vol.tail(10).sum() > 0 else 0
    avg_vol = float(vol.rolling(window=20).mean().iloc[-1])
    vol_ratio = float(vol.iloc[-1]) / avg_vol if avg_vol > 0 else 1.0
    hari_ini = float(mf_multiplier.iloc[-1])

    if cmf_10 >= 0.15 and (vol_ratio >= 1.3 or hari_ini > 0.3):
        return "BIG ACCUMULATION"
    elif cmf_10 >= 0.05:
        return "ACCUMULATION"
    elif cmf_10 <= -0.15 and (vol_ratio >= 1.3 or hari_ini < -0.3):
        return "BIG DISTRIBUTION"
    elif cmf_10 <= -0.05:
        return "DISTRIBUTION"
    return "NEUTRAL"


def proses_semua_saham():
    kode_saham = ambil_semua_emiten_bei()
    batch_size = 200
    hasil_sementara = []

    for i in range(0, len(kode_saham), batch_size):
        batch = kode_saham[i:i + batch_size]
        tickers = [f"{k}.JK" for k in batch]
        data_bulk = yf.download(tickers, period="3mo", group_by="ticker", threads=True, progress=False)

        for kode in batch:
            ticker = f"{kode}.JK"
            try:
                if ticker not in data_bulk.columns.get_level_values(0):
                    continue
                df = data_bulk[ticker].dropna(subset=["Close"])
                if len(df) < 26:
                    continue

                close = df["Close"]
                high = df["High"]
                low = df["Low"]
                vol = df["Volume"]

                harga = float(close.iloc[-1])
                avg_vol = float(vol.rolling(window=20).mean().iloc[-1])
                is_watchlist = kode in EMITEN_CADANGAN

                if not is_watchlist and (harga <= 50 and avg_vol < 10000):
                    continue

                perubahan = float(((harga - close.iloc[-2]) / close.iloc[-2]) * 100)
                ema20_series = close.ewm(span=20, adjust=False).mean()
                ema20 = float(ema20_series.iloc[-1])
                ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])

                delta = close.diff()
                gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
                loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
                rs = gain / loss
                rsi_val = (100 - (100 / (1 + rs))).iloc[-1]
                rsi = float(rsi_val) if pd.notna(rsi_val) else 50.0

                ema12 = close.ewm(span=12, adjust=False).mean()
                ema26 = close.ewm(span=26, adjust=False).mean()
                macd_line = ema12 - ema26
                signal_line = macd_line.ewm(span=9, adjust=False).mean()
                macd_status = "Bullish" if macd_line.iloc[-1] > signal_line.iloc[-1] else "Bearish"

                sma20 = close.rolling(window=20).mean()
                std20 = close.rolling(window=20).std()
                bb_upper = float((sma20 + (2 * std20)).iloc[-1])
                bb_lower = float((sma20 - (2 * std20)).iloc[-1])
                bb_text = f"{round(bb_lower)} - {round(bb_upper)}"

                support_20 = float(low.tail(20).min())
                resistance_20 = float(high.tail(20).max())
                atr = float((high - low).tail(14).mean())
                target_tp = round(harga + (2 * atr))
                stop_loss = round(max(support_20 * 0.98, harga - (1.5 * atr)))

                vol_ratio = round(float(vol.iloc[-1]) / avg_vol, 2) if avg_vol > 0 else 1.0
                _, skor_awal, _, _ = buat_analisis_ai(harga, ema20, ema50, rsi, vol_ratio, 0)
                status_bandar = cek_akumulasi_distribusi(close, high, low, vol)
                
                df_chart = df.tail(30)
                ema_chart = ema20_series.tail(30)
                candles = []
                for idx_c in range(len(df_chart)):
                    row = df_chart.iloc[idx_c]
                    candles.append([
                        round(float(row["Open"]), 1),
                        round(float(row["High"]), 1),
                        round(float(row["Low"]), 1),
                        round(float(row["Close"]), 1),
                        round(float(ema_chart.iloc[idx_c]), 1)
                    ])

                hasil_sementara.append({
                    "kode": kode,
                    "is_watchlist": is_watchlist,
                    "harga": round(harga, 1),
                    "perubahan": round(perubahan, 2),
                    "ema20": round(ema20, 1),
                    "ema50": round(ema50, 1),
                    "rsi": round(rsi, 1),
                    "macd": macd_status,
                    "bb": bb_text,
                    "support": round(support_20, 1),
                    "resistance": round(resistance_20, 1),
                    "target_tp": round(target_tp, 1),
                    "stop_loss": round(stop_loss, 1),
                    "vol_ratio": vol_ratio,
                                        "bandar": status_bandar,
                                        
                    "skor_awal": skor_awal,
                    "candles": candles
                })
            except Exception:
                continue

    hasil_sementara.sort(key=lambda x: (x["is_watchlist"], x["skor_awal"]), reverse=True)
    hasil_final = []

    for idx, item in enumerate(hasil_sementara):
        kode = item["kode"]
        nama_perusahaan = kode
        sektor = "BEI"
        per, pbv, eps, bvps, roe, harga_wajar, mos = 0, 0, 0, 0, 0, 0, 0
        status_valuasi = "N/A"

        if idx < 250 or item["is_watchlist"]:
            try:
                info = yf.Ticker(f"{kode}.JK").info
                nama_perusahaan = info.get("shortName", kode)
                sektor = info.get("sector", "BEI")
                per_raw = info.get("trailingPE", 0)
                pbv_raw = info.get("priceToBook", 0)
                per = round(per_raw, 2) if isinstance(per_raw, (int, float)) and per_raw > 0 else 0
                pbv = round(pbv_raw, 2) if isinstance(pbv_raw, (int, float)) and pbv_raw > 0 else 0

                eps_raw = info.get("trailingEps") or 0
                bvps_raw = info.get("bookValue") or 0
                roe_raw = info.get("returnOnEquity") or 0
                eps = round(eps_raw, 2) if isinstance(eps_raw, (int, float)) else 0
                bvps = round(bvps_raw, 2) if isinstance(bvps_raw, (int, float)) else 0
                roe = round(roe_raw * 100, 2) if isinstance(roe_raw, (int, float)) else 0

                if eps > 0 and bvps > 0:
                    harga_wajar = round(math.sqrt(22.5 * eps * bvps))
                    mos = round(((harga_wajar - item["harga"]) / harga_wajar) * 100, 1)
                    status_valuasi = f"Undervalued ({mos}%)" if mos > 0 else f"Overvalued ({mos}%)"
                else:
                    status_valuasi = "N/A (EPS/BVPS Negatif)"
                time.sleep(0.15)
            except Exception:
                pass

        sinyal, skor_ai, singkat, lengkap = buat_analisis_ai(
            item["harga"], item["ema20"], item["ema50"], item["rsi"], item["vol_ratio"], mos
        )
        chart_data = item["candles"] if (idx < 250 or item["is_watchlist"]) else []

        hasil_final.append({
            "ticker": kode,
            "nama": nama_perusahaan,
            "sektor": sektor,
            "harga": item["harga"],
            "perubahan_persen": item["perubahan"],
            "ema20": item["ema20"],
            "ema50": item["ema50"],
            "rsi": item["rsi"],
            "macd": item["macd"],
            "bb": item["bb"],
            "vol_ratio": item["vol_ratio"],
            "per": per,
            "pbv": pbv,
            "eps": eps,
            "bvps": bvps,
            "roe": roe,
            "harga_wajar": harga_wajar,
            "mos": mos,
            "status_valuasi": status_valuasi,
            "support": item["support"],
            "resistance": item["resistance"],
            "tp": item["target_tp"],
            "sl": item["stop_loss"],
            "sinyal": sinyal,
            "skor_ai": skor_ai,
                    "bandar": item["bandar"],
            "alasan_singkat": f"[{item['bandar']}] {singkat}",
            "analisa_lengkap": f"Status Dana: {item['bandar']}. {lengkap}",
            
            "candles": chart_data
        })

    hasil_final.sort(key=lambda x: x["skor_ai"], reverse=True)
    output = {
        "last_updated": datetime.datetime.now().strftime("%d %b %Y, %H:%M WIB"),
        "total_emiten": len(hasil_final),
        "data": hasil_final
    }

    with open("data_screener.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    proses_semua_saham()
