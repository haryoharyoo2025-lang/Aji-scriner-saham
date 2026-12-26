import json
import datetime
import yfinance as yf

EMITENS = [
    "BBCA.JK", "BBRI.JK", "BMRI.JK", "BBNI.JK", "TLKM.JK",
    "ASII.JK", "UNTR.JK", "ADRO.JK", "PTBA.JK", "ANTM.JK",
    "INDF.JK", "ICBP.JK", "AMRT.JK", "GOTO.JK", "BREN.JK",
    "HRTA.JK", "DSNG.JK", "CLEO.JK", "MEDC.JK", "PGAS.JK"
]

def analisa_cerdas_lokal(ticker):
    saham = yf.Ticker(ticker)
    df = saham.history(period="3mo")
    if len(df) < 20:
        return None

    close = df["Close"]
    vol = df["Volume"]
    harga = float(close.iloc[-1])
    perubahan = float(((harga - close.iloc[-2]) / close.iloc[-2]) * 100)
    
    ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
    ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])

    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    rsi = float((100 - (100 / (1 + rs))).iloc[-1])

    vol_ratio = float(vol.iloc[-1] / vol.rolling(window=20).mean().iloc[-1])

    info = saham.info
    per = info.get("trailingPE", 0)
    pbv = info.get("priceToBook", 0)
    per = round(per, 2) if isinstance(per, (int, float)) else 0
    pbv = round(pbv, 2) if isinstance(pbv, (int, float)) else 0

    skor = 50
    catatan = []

    if harga > ema20 and ema20 > ema50:
        skor += 15
        catatan.append("Uptrend kuat di atas EMA20 & EMA50")
    elif harga > ema20:
        skor += 8
        catatan.append("Rebound di atas EMA20")
    else:
        skor -= 10
        catatan.append("Tren melemah di bawah EMA20")

    if rsi < 32:
        skor += 15
        catatan.append(f"Jenuh jual (RSI {rsi:.0f}), potensi pantulan")
    elif 50 <= rsi <= 68:
        skor += 10
        catatan.append("Momentum bullish sehat")
    elif rsi > 75:
        skor -= 10
        catatan.append("Overbought, rawan profit taking")

    if vol_ratio >= 1.5:
        skor += 12
        catatan.append(f"Lonjakan volume {vol_ratio:.1f}x rata-rata")

    if 0 < per < 12 and 0 < pbv < 1.5:
        skor += 8
        catatan.append("Valuasi murah (Undervalued)")

    skor = max(1, min(99, skor))
    if skor >= 75:
        sinyal = "STRONG BUY"
    elif skor >= 60:
        sinyal = "BUY"
    elif skor >= 45:
        sinyal = "WAIT"
    else:
        sinyal = "SELL"

    return {
        "ticker": ticker.replace(".JK", ""),
        "harga": round(harga, 0),
        "perubahan_persen": round(perubahan, 2),
        "rsi": round(rsi, 1),
        "per": per,
        "pbv": pbv,
        "sinyal": sinyal,
        "skor_ai": skor,
        "alasan_singkat": ". ".join(catatan[:2]) + "."
    }

if __name__ == "__main__":
    hasil = []
    for t in EMITENS:
        try:
            data = analisa_cerdas_lokal(t)
            if data:
                hasil.append(data)
        except Exception as e:
            print(f"Error {t}: {e}")

    hasil.sort(key=lambda x: x["skor_ai"], reverse=True)

    wib = datetime.timezone(datetime.timedelta(hours=7))
    waktu_sekarang = datetime.datetime.now(wib).strftime("%d %b %Y, %H:%M WIB")

    output = {
        "last_updated": waktu_sekarang,
        "data": hasil
    }

    with open("data_screener.json", "w") as f:
        json.dump(output, f, indent=2)
    print("Selesai memperbarui data_screener.json!")
