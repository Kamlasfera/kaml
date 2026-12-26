# -*- coding: utf-8 -*-
import time, requests, statistics, os, threading
TOKEN = os.environ.get("TOKEN","")
API = f"https://api.telegram.org/bot{TOKEN}"
SYMBOLS = {"GOLD": ("PAXGUSDT", "🥇 XAU/USD GOLD"), "BTC": ("BTCUSDT", "₿ BTC/USD BITCOIN")}

def send(chat_id, text):
    kb = {"keyboard": [[{"text": "🥇 GOLD 1m"}, {"text": "🥇 GOLD 5m"}, {"text": "🥇 GOLD 15m"}],
                       [{"text": "₿ BTC 1m"}, {"text": "₿ BTC 5m"}, {"text": "₿ BTC 15m"}],
                       [{"text": "📊 تحليل GOLD"}, {"text": "📊 تحليل BTC"}]], "resize_keyboard": True}
    requests.post(f"{API}/sendMessage", json={"chat_id": chat_id, "text": text, "reply_markup": kb}, timeout=15)

def candles(symbol, interval):
    mins={"1m":1,"5m":5,"15m":15}[interval]
    cb={"BTCUSDT":"BTC-USD","PAXGUSDT":"PAXG-USD"}[symbol]
    try:
        r=requests.get(f"https://api.exchange.coinbase.com/products/{cb}/candles",params={"granularity":mins*60},timeout=15,headers={"User-Agent":"kaml-bot"})
        r.raise_for_status(); data=sorted(r.json())[-100:]; return [float(x[4]) for x in data]
    except Exception as e: print("coinbase",e)
    kr={"BTCUSDT":"XBTUSD","PAXGUSDT":"PAXGUSD"}[symbol]
    r=requests.get("https://api.kraken.com/0/public/OHLC",params={"pair":kr,"interval":mins},timeout=15)
    r.raise_for_status(); res=r.json()["result"]; key=[k for k in res if k!="last"][0]
    return [float(x[4]) for x in res[key][-100:]]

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


def candles_ohlc(symbol, interval="15m"):
    mins={"1m":1,"5m":5,"15m":15}[interval]
    cb={"BTCUSDT":"BTC-USD","PAXGUSDT":"PAXG-USD"}[symbol]
    try:
        r=requests.get(f"https://api.exchange.coinbase.com/products/{cb}/candles",params={"granularity":mins*60},timeout=15,headers={"User-Agent":"kaml-bot"})
        r.raise_for_status(); data=sorted(r.json())
        return [{"t":int(x[0]),"l":float(x[1]),"h":float(x[2]),"o":float(x[3]),"c":float(x[4])} for x in data]
    except Exception as e: print("coinbase ohlc",e)
    kr={"BTCUSDT":"XBTUSD","PAXGUSDT":"PAXGUSD"}[symbol]
    r=requests.get("https://api.kraken.com/0/public/OHLC",params={"pair":kr,"interval":mins},timeout=15)
    r.raise_for_status(); res=r.json()["result"]; key=[k for k in res if k!="last"][0]
    return [{"t":int(x[0]),"o":float(x[1]),"h":float(x[2]),"l":float(x[3]),"c":float(x[4])} for x in res[key]]

def london_signal(kind="GOLD"):
    # Same as KamlLondonV5: range 00:00-08:00 server time (UTC+2), trade 08:00-12:00, SL=range/2, TP=1.5*SL
    import datetime
    tz=datetime.timezone(datetime.timedelta(hours=2))
    now=datetime.datetime.now(tz)
    cs=candles_ohlc(SYMBOLS[kind][0],"15m")
    today=[c for c in cs if datetime.datetime.fromtimestamp(c["t"],tz).date()==now.date()]
    rng=[c for c in today if 0 <= datetime.datetime.fromtimestamp(c["t"],tz).hour < 8]
    if not rng or not today: return f"{SYMBOLS[kind][1]} London V5\n⚠️ ما في بيانات نطاق اليوم لسا"
    hi=max(c["h"] for c in rng); lo=min(c["l"] for c in rng); rng_size=hi-lo
    price=today[-1]["c"]; prev=today[-2]["c"] if len(today)>1 else price
    sl_dist=rng_size*0.5; tp_dist=sl_dist*1.5
    head=f"{SYMBOLS[kind][1]} London V5\n━━━━━━━━━━━━━━\n💰 السعر: {price:.2f}\nنطاق الصبح: {lo:.2f} - {hi:.2f}\n"
    if not (8 <= now.hour < 12):
        # All-day mode: rolling 4-hour range (16 x 15m candles before last 2), same SL/TP ratios
        cs15=candles_ohlc(SYMBOLS[kind][0],"15m")
        if len(cs15)<20: return head+"\n⚪ WAIT - ما في بيانات كافية"
        box=cs15[-18:-2]; hi=max(c["h"] for c in box); lo=min(c["l"] for c in box)
        rng_size=hi-lo; price=cs15[-1]["c"]; prev=cs15[-2]["c"]
        sl_dist=rng_size*0.5; tp_dist=sl_dist*1.5
        head=f"{SYMBOLS[kind][1]} طول اليوم\n━━━━━━━━━━━━━━\n💰 السعر: {price:.2f}\nنطاق آخر 4 ساعات: {lo:.2f} - {hi:.2f}\n"
        if price>hi and prev<=hi:
            return head+f"\n🔥 كسر لفوق 🟢 BUY\n🎯 TP: {price+tp_dist:.2f}\n🛑 SL: {price-sl_dist:.2f}\n━━━━━━━━━━━━━━\n⚠️ كسر نطاق، مو ضمان ربح"
        if price<lo and prev>=lo:
            return head+f"\n🔥 كسر لتحت 🔴 SELL\n🎯 TP: {price-tp_dist:.2f}\n🛑 SL: {price+sl_dist:.2f}\n━━━━━━━━━━━━━━\n⚠️ كسر نطاق، مو ضمان ربح"
        if price>hi or price<lo:
            return head+"\n⚪ الكسر صار قبل، لا تلحق الصفقة"
        return head+"\n⚪ WAIT - لسا جوات النطاق، ما صار كسر"
    if price>hi and prev<=hi:
        return head+f"\n🔥 كسر لفوق 🟢 BUY\n🎯 TP: {price+tp_dist:.2f}\n🛑 SL: {price-sl_dist:.2f}\n━━━━━━━━━━━━━━\n⚠️ نفس منطق V5، مو ضمان ربح"
    if price<lo and prev>=lo:
        return head+f"\n🔥 كسر لتحت 🔴 SELL\n🎯 TP: {price-tp_dist:.2f}\n🛑 SL: {price+sl_dist:.2f}\n━━━━━━━━━━━━━━\n⚠️ نفس منطق V5، مو ضمان ربح"
    if price>hi or price<lo:
        return head+"\n⚪ الكسر صار قبل، لا تلحق الصفقة"
    return head+"\n⚪ WAIT - لسا جوات النطاق، ما صار كسر"


def swings(cs):
    hi=[]; lo=[]
    for i in range(2,len(cs)-2):
        if cs[i]["h"]==max(c["h"] for c in cs[i-2:i+3]): hi.append((i,cs[i]["h"]))
        if cs[i]["l"]==min(c["l"] for c in cs[i-2:i+3]): lo.append((i,cs[i]["l"]))
    return hi,lo

def analysis(kind):
    cs=candles_ohlc(SYMBOLS[kind][0],"15m")[-96:]
    price=cs[-1]["c"]; hi,lo=swings(cs)
    def lab(points,up):
        out=[]
        for j,(i,v) in enumerate(points):
            if j==0: out.append((i,v,"H" if up else "L"))
            else: out.append((i,v,("HH" if v>points[j-1][1] else "LH") if up else ("HL" if v>points[j-1][1] else "LL")))
        return out
    H=lab(hi,True); L=lab(lo,False)
    res=max(c["h"] for c in cs[-48:]); sup=min(c["l"] for c in cs[-48:])
    bos="ما في كسر هيكل واضح"
    if hi and price>hi[-1][1]: bos=f"BOS صاعد 🟢 كسر آخر قمة {hi[-1][1]:.2f}"
    elif lo and price<lo[-1][1]: bos=f"BOS هابط 🔴 كسر آخر قاع {lo[-1][1]:.2f}"
    trend="صاعد" if len(H)>=2 and len(L)>=2 and H[-1][2]=="HH" and L[-1][2]=="HL" else "هابط" if len(H)>=2 and len(L)>=2 and H[-1][2]=="LH" and L[-1][2]=="LL" else "متذبذب / غير واضح"
    eql=""
    if len(lo)>=2 and abs(lo[-1][1]-lo[-2][1])/price*100<0.05: eql=f"\nEQL سيولة قيعان متساوية عند {lo[-1][1]:.2f} ⚠️"
    if len(hi)>=2 and abs(hi[-1][1]-hi[-2][1])/price*100<0.05: eql+=f"\nEQH سيولة قمم متساوية عند {hi[-1][1]:.2f} ⚠️"
    txt=(f"📊 تحليل {SYMBOLS[kind][1]} - 15m\n━━━━━━━━━━━━━━\n💰 السعر: {price:.2f}\nالاتجاه: {trend}\n{bos}\n"
         f"آخر قمم: {' '.join(x[2]+' '+format(x[1],'.2f') for x in H[-3:])}\n"
         f"آخر قيعان: {' '.join(x[2]+' '+format(x[1],'.2f') for x in L[-3:])}\n"
         f"مقاومة: {res:.2f}\nدعم: {sup:.2f}{eql}\n━━━━━━━━━━━━━━\n⚠️ تحليل هيكل بس، مو إشارة دخول")
    return txt,cs,H,L,sup,res

def send_chart(chat_id,kind):
    txt,cs,H,L,sup,res=analysis(kind)
    try:
        from PIL import Image,ImageDraw
        W,Hh=1000,600; img=Image.new("RGB",(W,Hh),(10,12,20)); d=ImageDraw.Draw(img)
        mn=min(c["l"] for c in cs); mx=max(c["h"] for c in cs); pad=(mx-mn)*0.08 or 1; mn-=pad; mx+=pad
        X=lambda i: 40+i*(W-140)/max(len(cs)-1,1)
        Y=lambda v: 40+(mx-v)*(Hh-80)/(mx-mn)
        for v,col,name in [(res,(255,80,80),"Resistance"),(sup,(80,255,140),"Support")]:
            d.line([(40,Y(v)),(W-100,Y(v))],fill=col,width=2); d.text((W-95,Y(v)-6),f"{name} {v:.2f}",fill=col)
        bw=max(3,(W-140)/len(cs)*0.6)
        for i,c in enumerate(cs):
            col=(0,200,160) if c["c"]>=c["o"] else (230,60,80)
            d.line([(X(i),Y(c["h"])),(X(i),Y(c["l"]))],fill=col,width=2)
            d.rectangle([X(i)-bw/2,Y(max(c["o"],c["c"])),X(i)+bw/2,Y(min(c["o"],c["c"]))],fill=col)
        for i,v,t in H[-6:]: d.text((X(i)-10,Y(v)-18),t,fill=(255,220,120))
        for i,v,t in L[-6:]: d.text((X(i)-10,Y(v)+6),t,fill=(140,200,255))
        d.text((40,12),f"{kind} 15m  price {cs[-1]['c']:.2f}",fill=(255,255,255))
        import io; buf=io.BytesIO(); img.save(buf,"PNG"); buf.seek(0)
        requests.post(f"{API}/sendPhoto",data={"chat_id":chat_id,"caption":txt[:1000]},files={"photo":("chart.png",buf,"image/png")},timeout=20)
    except Exception as e:
        print("chart",e); send(chat_id,txt)


from flask import Flask, request
app = Flask(__name__)
CHAT_ID = os.environ.get("CHAT_ID","")

@app.route("/")
def home(): return "Kaml Bot ALL DAY GOLD+BTC"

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
        elif "تحليل" in text and "BTC" in text: send_chart(chat,"BTC")
        elif "تحليل" in text: send_chart(chat,"GOLD")
        elif "BTC" in text: send(chat, london_signal("BTC"))
        elif "GOLD" in text: send(chat, london_signal("GOLD"))
        else: send(chat, "اختار من الأزرار تحت 👇")
      except Exception as e:
        print("ERR", e); send(chat, "⚠️ خطأ مؤقت، جرب بعد دقيقة")
    return "ok"

@app.route("/cron")
def cron():
    if not CHAT_ID: return "no CHAT_ID"
    sent=[]
    for kind in ("GOLD","BTC"):
        try:
            txt=london_signal(kind)
            if "كسر لفوق" in txt or "كسر لتحت" in txt:
                send(CHAT_ID, "⏰ إشارة كسر\n\n"+txt); sent.append(kind)
        except Exception as e: print(e)
    return "sent: "+",".join(sent)
