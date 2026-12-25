# -*- coding: utf-8 -*-
import time, requests, statistics, os, threading
TOKEN = os.environ.get("TOKEN","")
API = f"https://api.telegram.org/bot{TOKEN}"
SYMBOLS = {"GOLD": ("PAXGUSDT", "🥇 XAU/USD GOLD"), "BTC": ("BTCUSDT", "₿ BTC/USD BITCOIN")}

def send(chat_id, text):
    kb = {"keyboard": [[{"text": "🥇 GOLD 1m"}, {"text": "🥇 GOLD 5m"}, {"text": "🥇 GOLD 15m"}],
                       [{"text": "₿ BTC 1m"}, {"text": "₿ BTC 5m"}, {"text": "₿ BTC 15m"}]], "resize_keyboard": True}
    requests.post(f"{API}/sendMessage", json={"chat_id": chat_id, "text": text, "reply_markup": kb}, timeout=15)

def candles(symbol, interval):
    last=None
    for host in ("https://data-api.binance.vision","https://api.binance.com","https://api1.binance.com"):
        try:
            r = requests.get(host+"/api/v3/klines", params={"symbol": symbol, "interval": interval, "limit": 100}, timeout=15)
            r.raise_for_status(); return [float(x[4]) for x in r.json()]
        except Exception as e: last=e
    raise last

def ema(p, period):
    k = 2/(period+1); e = p[0]
    for x in p[1:]: e = x*k + e*(1-k)
    return e

def rsi(p, period=14):
    g = [max(p[i]-p[i-1], 0) for i in range(1, len(p))]
    l = [max(p[i-1]-p[i], 0) for i in range(1, len(p))]
    ag, al = statistics.mean(g[-period:]), statistics.mean(l[-period:]) or 1e-9
    return 100 - 100/(1+ag/al)

def signal(kind, interval):
    symbol, name = SYMBOLS[kind]; p = candles(symbol, interval)
    price, e9, e21, r = p[-1], ema(p, 9), ema(p, 21), rsi(p)
    mom = (p[-1]-p[-6]) / p[-1] * 100
    support, resistance = min(p[-20:]), max(p[-20:])
    flat = (max(p[-6:])-min(p[-6:]))/price*100 < 0.05
    score = (2 if e9 > e21 else -2) + (1 if price > e21 else -1) + (1 if 50 < r < 70 else -1 if 30 < r < 50 else 0) + (1 if mom > 0 else -1)
    if flat or abs(score) < 3: direction = "WAIT ⚪ لا تدخل"
    elif score >= 3: direction = "UP 🟢 BUY"
    else: direction = "DOWN 🔴 SELL"
    dist = price*0.001
    tp = price+dist*2 if "BUY" in direction else price-dist*2
    sl = price-dist if "BUY" in direction else price+dist
    dec = 2
    return (f"{name} - {interval}\n━━━━━━━━━━━━━━\n💰 السعر: {price:.{dec}f}\n\n"
            f"🔥 الإشارة: {direction}\nقوة الإشارة: {abs(score)}/5\n"
            f"{'⚠️ السوق واقف / مسكر' if flat else ''}\n\n"
            f"Trend: {'up' if e9>e21 else 'down'}\nRSI: {r:.1f}\nMomentum: {mom:+.3f}%\n"
            f"Support: {support:.{dec}f}\nResistance: {resistance:.{dec}f}\n\n"
            f"🎯 TP: {tp:.{dec}f}\n🛑 SL: {sl:.{dec}f}\n━━━━━━━━━━━━━━\n⚠️ مو ضمان ربح، لا تدخل اذا WAIT")


from flask import Flask, request
app = Flask(__name__)
CHAT_ID = os.environ.get("CHAT_ID","")

@app.route("/")
def home(): return "Kaml Bot is running"

@app.route("/setwebhook")
def setwebhook():
    r = requests.get(f"{API}/setWebhook", params={"url": request.host_url + "webhook"}, timeout=15)
    return r.text

@app.route("/webhook", methods=["POST"])
def webhook():
    msg = request.get_json(force=True).get("message", {})
    chat = msg.get("chat", {}).get("id"); text = msg.get("text", "")
    if chat:
      try:
        if text == "/start": send(chat, "👋 أهلا كامل\nاختار دهب أو بيتكوين من الأزرار تحت")
        elif text == "/id": send(chat, f"CHAT_ID: {chat}")
        elif "BTC" in text: send(chat, signal("BTC", "15m" if "15m" in text else "5m" if "5m" in text else "1m"))
        elif "GOLD" in text: send(chat, signal("GOLD", "15m" if "15m" in text else "5m" if "5m" in text else "1m"))
        else: send(chat, "اختار من الأزرار تحت 👇")
      except Exception as e:
        print("ERR", e); send(chat, "⚠️ خطأ مؤقت، جرب بعد دقيقة")
    return "ok"

@app.route("/cron")
def cron():
    if not CHAT_ID: return "no CHAT_ID"
    sent = []
    for kind in ("GOLD", "BTC"):
        try:
            txt = signal(kind, "15m")
            if "WAIT" not in txt and ("4/5" in txt or "5/5" in txt):
                send(CHAT_ID, "⏰ إشارة تلقائية\n\n" + txt); sent.append(kind)
        except Exception as e: print(e)
    return "sent: " + ",".join(sent)
