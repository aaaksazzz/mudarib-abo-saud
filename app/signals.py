from statistics import mean, pstdev
import math

def _ema(values, period):
    alpha=2/(period+1); out=[values[0]]
    for value in values[1:]: out.append(value*alpha+out[-1]*(1-alpha))
    return out

def _rsi(closes, period=14):
    changes=[closes[i]-closes[i-1] for i in range(1,len(closes))]
    gains,losses=[max(x,0) for x in changes],[max(-x,0) for x in changes]
    ag,al=mean(gains[-period:]),mean(losses[-period:])
    if ag==al==0: return 50.0
    if al==0: return 100.0
    if ag==0: return 0.0
    return 100-100/(1+ag/al)

def _atr_series(highs,lows,closes):
    tr=[max(highs[i]-lows[i],abs(highs[i]-closes[i-1]),abs(lows[i]-closes[i-1])) for i in range(1,len(closes))]
    return [mean(tr[max(0,i-13):i+1]) for i in range(len(tr))]

def _adx(highs,lows,closes,period=14):
    tr,plus,minus=[],[],[]
    for i in range(1,len(closes)):
        up,down=highs[i]-highs[i-1],lows[i-1]-lows[i]
        plus.append(up if up>down and up>0 else 0); minus.append(down if down>up and down>0 else 0)
        tr.append(max(highs[i]-lows[i],abs(highs[i]-closes[i-1]),abs(lows[i]-closes[i-1])))
    if len(tr)<period*2: return 0.0,0.0,0.0
    dx=[]
    for i in range(period-1,len(tr)):
        atr=mean(tr[i-period+1:i+1])
        if atr<=0: continue
        p=100*mean(plus[i-period+1:i+1])/atr; m=100*mean(minus[i-period+1:i+1])/atr
        dx.append(100*abs(p-m)/(p+m) if p+m else 0)
    den=mean(tr[-period:])
    return (mean(dx[-period:]) if dx else 0,100*mean(plus[-period:])/den,100*mean(minus[-period:])/den) if den>0 else (0.0,0.0,0.0)

def _supertrend(highs,lows,closes,atr_values,multiplier=3):
    if len(atr_values)<2: return None
    upper,lower=[],[]
    for i,atr in enumerate(atr_values):
        mid=(highs[i+1]+lows[i+1])/2; bu,bl=mid+multiplier*atr,mid-multiplier*atr
        if i==0: upper.append(bu); lower.append(bl); continue
        pc=closes[i]
        upper.append(bu if bu<upper[-1] or pc>upper[-1] else upper[-1])
        lower.append(bl if bl>lower[-1] or pc<lower[-1] else lower[-1])
    trend="BUY" if closes[1]>upper[0] else "SELL"
    for i in range(1,len(upper)):
        close=closes[i+1]
        if trend=="SELL" and close>upper[i]: trend="BUY"
        elif trend=="BUY" and close<lower[i]: trend="SELL"
    return trend

def analyze(candles):
    """Normal-direction technical analysis; derive risk levels from actual candles."""
    if len(candles)<60: return {"status":"insufficient_data","reason":"نحتاج 60 شمعة مكتملة على الأقل"}
    opens=[float(x["open"]) for x in candles]; closes=[float(x["close"]) for x in candles]
    highs=[float(x["high"]) for x in candles]; lows=[float(x["low"]) for x in candles]
    volumes=[float(x.get("volume",0) or 0) for x in candles]
    if any(not math.isfinite(v) for seq in (opens,closes,highs,lows,volumes) for v in seq):
        return {"status":"invalid_data","reason":"بيانات الأسعار أو الأحجام غير صالحة"}
    if any(p<=0 for seq in (opens,closes,highs,lows) for p in seq) or any(v<0 for v in volumes) or any(h<max(o,c,l) or l>min(o,c,h) for o,h,l,c in zip(opens,highs,lows,closes)):
        return {"status":"invalid_data","reason":"ترتيب أسعار الشموع أو الأحجام غير صالح"}
    e20,e50=_ema(closes,20),_ema(closes,50)
    macd=[a-b for a,b in zip(_ema(closes,12),_ema(closes,26))]
    hist=macd[-1]-_ema(macd,9)[-1]; rsi=_rsi(closes)
    atrs=_atr_series(highs,lows,closes); atr=atrs[-1] if atrs else 0
    adx,pdi,mdi=_adx(highs,lows,closes); last=closes[-1]
    rh,rl=max(highs[-20:-1]),min(lows[-20:-1])
    mid,dev=mean(closes[-20:]),pstdev(closes[-20:])
    st=_supertrend(highs,lows,closes,atrs); vavg=mean(volumes[-20:])
    vconfirm=bool(vavg and volumes[-1]>=vavg)
    bull=[last>e20[-1]>e50[-1],hist>0,rsi>=52,st=="BUY",pdi>mdi and adx>=18,last>rh,vconfirm and closes[-1]>opens[-1]]
    bear=[last<e20[-1]<e50[-1],hist<0,rsi<=48,st=="SELL",mdi>pdi and adx>=18,last<rl,vconfirm and closes[-1]<opens[-1]]
    bs,ss=sum(bull),sum(bear)
    direction="BUY" if bs>=3 and bs>ss else "SELL" if ss>=3 and ss>bs else "NEUTRAL"
    methods=["EMA20/EMA50","RSI14","MACD12/26/9","ATR14","ADX14","Supertrend(3,14)","Bollinger20","Swing S/R","Fibonacci","Volume profile proxy","Volume confirmation","Breakout/price action"]
    span=rh-rl; fib={str(x):round(rh-span*x,8) for x in (0.236,0.382,0.5,0.618,0.786)}
    bins={}
    for c in candles[-100:]:
        p=round(float(c["close"]),4); bins[p]=bins.get(p,0)+float(c.get("volume",0) or 0)
    diag={"rsi14":round(rsi,2),"macd_histogram":round(hist,8),"adx14":round(adx,2),"plus_di":round(pdi,2),"minus_di":round(mdi,2),"supertrend":st,"bollinger_upper":round(mid+2*dev,8),"bollinger_lower":round(mid-2*dev,8),"swing_high":round(rh,8),"swing_low":round(rl,8),"fibonacci_retracements":fib,"volume_profile_poc":max(bins,key=bins.get) if bins and max(bins.values())>0 else None,"volume_confirmed":vconfirm,"bullish_votes":bs,"bearish_votes":ss,"inverse_strategy":False}
    if direction=="NEUTRAL" or atr<=0: return {"status":"no_signal","direction":direction,"reason":"تأكيد المؤشرات الفنية غير كافٍ أو الاتجاه متعارض","method":", ".join(methods),"diagnostics":diag}
    entry=last; stop=min(rl,entry-1.5*atr) if direction=="BUY" else max(rh,entry+1.5*atr)
    risk=abs(entry-stop)
    if risk<=0 or not math.isfinite(risk): return {"status":"no_signal","reason":"مستوى المخاطرة غير صالح","method":", ".join(methods),"diagnostics":diag}
    sign=1 if direction=="BUY" else -1
    return {"status":"candidate","direction":direction,"entry":round(entry,8),"stop":round(stop,8),"targets":[round(entry+sign*risk*x,8) for x in (1,2,3)],"risk_reward":3.0,"method":", ".join(methods),"confidence":round(max(bs,ss)/7*100,1),"reason":f"اتجاه {direction} مدعوم بـ {max(bs,ss)} من 7 إشارات فنية؛ الأهداف والوقف محسوبة من ATR والحركة الأخيرة وليست ضماناً.","diagnostics":diag}
