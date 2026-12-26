import json
import datetime
import yfinance as yf
import pandas as pd

# Gabungan lengkap emiten dari Watchlist Stockbit Anda + Saham Likuid BEI
KODE_SAHAM = sorted(list(set([
    "AADI", "AALI", "ADMF", "ADMR", "ADRO", "AGII", "AGRO", "AKRA", "ALII", "AMMN",
    "AMRT", "ANJT", "ANTM", "APIC", "ARCI", "ARTO", "ASGR", "ASII", "ASLI", "ASSA",
    "AUTO", "AVIA", "AYAM", "BACH", "BANK", "BBCA", "BBHI", "BBKP", "BBNI", "BBRI",
    "BBRM", "BBSI", "BBTN", "BBYB", "BDMN", "BEEF", "BELI", "BEST", "BFIN", "BIPI",
    "BJBR", "BJTM", "BKSL", "BLES", "BMRI", "BNBA", "BNBR", "BNII", "BNLI", "BREN",
    "BRIS", "BRMS", "BRPT", "BSDE", "BSIM", "BSML", "BTPS", "BUDI", "BULL", "BUMI",
    "BUVA", "BWPT", "CARS", "CBRE", "CDIA", "CINT", "CITA", "CLEO", "CMNP", "CPIN",
    "CTBN", "CTRA", "CUAN", "DATA", "DCII", "DEWA", "DGWG", "DKFT", "DKHH", "DMAS",
    "DOID", "DOOH", "DRMA", "DSFI", "DSNG", "DSSA", "DYAN", "ELSA", "EMTK", "ENRG",
    "ERAA", "ESSA", "EXCL", "GOTO", "HEAL", "HRTA", "HRUM", "ICBP", "INCO", "INDF",
    "INDY", "INKP", "ISAT", "ITMG", "JPFA", "KLBF", "MAPI", "MBMA", "MDKA", "MEDC",
    "MIKA", "MINA", "MTEL", "MYOR", "NCKL", "PGAS", "PTBA", "PWON", "RAJA", "SIDO",
    "SMGR", "SMRA", "SSIA", "TINS", "TKIM", "TLKM", "TOWR", "TPIA", "TSPC", "ULTJ",
    "UNTR", "UNVR", "WINS"
])))

EMITENS = [f"{k}.JK" for k in KODE_SAHAM]

def proses_semua_saham():
    # Unduh data historis 3 bulan sekaligus agar super cepat
    data_bulk = yf.download(EMITENS, period="3mo", group_by="ticker", threads=True, progress=False)
    hasil = []

    for kode in KODE_SAHAM:
        ticker = f"{kode}.JK"
        try:
            df = data_bulk[ticker].dropna(subset=["Close"])
            if len(df) < 20:
                continue

            close = df["Close"]
            high = df["High"]
            low = df["Low"]
            vol = df["Volume"]

            harga = float(close.iloc[-1])
            perubahan = float(((harga - close.iloc[-2]) / close.iloc[-2]) * 100)

            ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
            ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])

            # Hitung RSI 14
            delta = close.diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi_val = (100 - (100 / (1 + rs))).iloc[-1]
            rsi = float(rsi_val) if pd.notna(rsi_val) else 50.0

            # Support, Resistance & ATR
            support_20 = float(low.tail(20).min())
            resistance_20 = float(high.tail(20).max())
            atr = float((high - low).tail(14).mean())

            target_tp = round(harga + (2 * atr), 0)
            stop_loss = round(max(support_20 * 0.98, harga - (1.5 * atr)), 0)

            avg_vol = float(vol.rolling(window=20).mean().iloc[-1])
            vol_ratio = float(vol.iloc[-1] / avg_vol) if avg_vol > 0 else 1.0

            # Ambil info fundamental ringkas
            info = yf.Ticker(ticker).info
            nama_perusahaan = info.get("shortName", kode)
            sektor = info.get("sector", "BEI")
            per = info.get("trailingPE", 0)
            pbv = info.get("priceToBook", 0)

            per = round(per, 2) if isinstance(per, (int, float)) and 0 < per < 500 else 0
            pbv = round(pbv, 2) if isinstance(pbv, (int, float)) and 0 < pbv < 100 else 0

            # Mesin Skoring & Analisa
            skor = 50
            catatan = []

            if harga > ema20 and ema20 > ema50:
                skor += 15
                catatan.append("Uptrend kuat di atas EMA20 & EMA50.")
            elif harga > ema20:
                skor += 8
                catatan.append("Rebound jangka pendek di atas EMA20.")
            else:
                skor -= 10
                catatan.append("Tren melemah di bawah EMA20.")

            if rsi < 32:
                skor += 15
                catatan.append(f"Jenuh jual (RSI {rsi:.0f}), potensi pantulan.")
            elif 50 <= rsi <= 68:
                skor += 10
                catatan.append("Momentum bullish sehat.")
            elif rsi > 75:
                skor -= 10
                catatan.append("Overbought, rawan profit taking.")

            if vol_ratio >= 1.5:
                skor += 12
                catatan.append(f"Lonjakan volume {vol_ratio:.1f}x rata-rata.")

            if 0 < per < 12 and 0 < pbv < 1.5:
                skor += 8
                catatan.append("Valuasi murah (Undervalued).")

            skor = max(1, min(99, skor))
            if skor >= 75:
                sinyal = "STRONG BUY"
            elif skor >= 60:
                sinyal = "BUY"
            elif skor >= 45:
                sinyal = "WAIT"
            else:
                sinyal = "SELL"

            hasil.append({
                "ticker": kode,
                "nama": nama_perusahaan,
                "sektor": sektor,
                "harga": round(harga, 0),
                "perubahan_persen": round(perubahan, 2),
                "ema20": round(ema20, 0),
                "ema50": round(ema50, 0),
                "rsi": round(rsi, 1),
                "vol_ratio": round(vol_ratio, 2),
                "per": per,
                "pbv": pbv,
                "support": round(support_20, 0),
                "resistance": round(resistance_20, 0),
                "tp": target_tp,
                "sl": stop_loss,
                "sinyal": sinyal,
                "skor_ai": skor,
                "alasan_singkat": " ".join(catatan[:2]),
                "analisa_lengkap": " ".join(catatan)
            })
        except Exception as e:
            print(f"Skip {kode}: {e}")

    hasil.sort(key=lambda x: x["skor_ai"], reverse=True)
    return hasil

if __name__ == "__main__":
    data_hasil = proses_semua_saham()
    wib = datetime.timezone(datetime.timedelta(hours=7))
    waktu_sekarang = datetime.datetime.now(wib).strftime("%d %b %Y, %H:%M WIB")

    output = {
        "last_updated": waktu_sekarang,
        "total_emiten": len(data_hasil),
        "data": data_hasil
    }

    with open("data_screener.json", "w") as f:
        json.dump(output, f, indent=2)
    print(f"Selesai memproses {len(data_hasil)} emiten!")
