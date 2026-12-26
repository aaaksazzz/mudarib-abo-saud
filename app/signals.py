from statistics import mean
def analyze(candles):
 if len(candles)<60: return {"status":"insufficient_data","reason":"نحتاج 60 شمعة مكتملة على الأقل"}
 c=[x["close"] for x in candles]; h=[x["high"] for x in candles]; l=[x["low"] for x in candles]
 def ema(vals,n):
  a=2/(n+1); out=[vals[0]]
  for v in vals[1:]: out.append(v*a+out[-1]*(1-a))
  return out
 e20,e50=ema(c,20),ema(c,50)
 trs=[max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])) for i in range(1,len(c))]
 atr=mean(trs[-14:]) if len(trs)>=14 else 0
 last=c[-1]; recent_high=max(h[-20:-1]); recent_low=min(l[-20:-1])
 # Directional gate: trend and EMA structure must agree; neutral means no trade.
 direction="BUY" if last>e20[-1]>e50[-1] else "SELL" if last<e20[-1]<e50[-1] else "NEUTRAL"
 if direction=="NEUTRAL" or atr<=0: return {"status":"no_signal","direction":direction,"reason":"الاتجاه غير متوافق"}
 entry=last
 stop= min(recent_low,entry-1.5*atr) if direction=="BUY" else max(recent_high,entry+1.5*atr)
 risk=abs(entry-stop)
 if risk<=0: return {"status":"no_signal","reason":"مخاطرة غير صالحة"}
 sign=1 if direction=="BUY" else -1
 return {"status":"candidate","direction":direction,"entry":round(entry,8),"stop":round(stop,8),"targets":[round(entry+sign*risk*x,8) for x in (1.5,2.5,3.5)],"risk_reward":3.5,"method":"EMA20/EMA50 + ATR14 + swing structure","reason":"اتجاه المتوسطات متوافق؛ إشارة بحثية وليست ضمان نجاح"}
