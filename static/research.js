const $=s=>document.querySelector(s);
const market=document.body.dataset.market||"";
let selectedTimeframe="4h",studyComplete=false,studyBias="UNAVAILABLE",studyConviction="LOW";
const names={BUY:"صاعد",SELL:"هابط",NEUTRAL:"متوازن",UNAVAILABLE:"غير متاح"};
const esc=v=>String(v??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=v=>v==null?"—":Number(v).toLocaleString("en-US",{maximumFraction:4});
function status(message,ready=false){const el=$("#study-status");if(el){el.classList.toggle("ready",ready);el.querySelector("span").textContent=message;}}
function moverList(items,cls){return (items||[]).length?items.map(x=>'<div class="mover-line"><b>'+esc(x.symbol)+'</b><span class="'+cls+'">'+(x.change_pct>0?"+":"")+fmt(x.change_pct)+'%</span></div>').join(""):'<div class="mover-line">لا تتوفر بيانات كافية</div>';}
function renderStudy(d){
 const b=d.breadth||{}, bias=d.market_direction||"UNAVAILABLE";
 const cls=bias==="BUY"?"buy":bias==="SELL"?"sell":"neutral";
 const bars=Math.max(0,Math.min(100,Number(b.bullish_pct)||0)), flat=Math.max(0,Math.min(100,Number(b.neutral_pct)||0)), down=Math.max(0,100-bars-flat);
 const tfs=(d.timeframe_study||[]).map(x=>'<div class="tf-item '+(x.direction==="BUY"?"buy":x.direction==="SELL"?"sell":"")+'"><b>'+esc(x.timeframe)+'</b><small>'+esc(names[x.direction]||x.direction)+'</small><small>'+esc(x.analyzed)+' رمز</small></div>').join("");
 $("#study-results").innerHTML='<div class="study-grid"><div><div class="bias-card"><small>الانحياز العام للسوق</small><div class="bias-value '+cls+'">'+esc(names[bias]||bias)+'</div><div class="bias-note">'+esc(d.message||"")+'</div><div class="metric-grid"><div class="metric up"><span class="metric-label">صاعد</span><b>'+esc(b.bullish_pct)+'%</b></div><div class="metric down"><span class="metric-label">هابط</span><b>'+esc(b.bearish_pct)+'%</b></div><div class="metric"><span class="metric-label">متوازن</span><b>'+esc(b.neutral_pct)+'%</b></div></div><div class="breadth-bar"><i style="width:'+bars+'%"></i><i style="width:'+flat+'%"></i><i style="width:'+down+'%"></i></div></div><div class="timeframes-card"><div class="subhead">توافق الأطر الزمنية</div><div class="tf-grid">'+(tfs||'<span>لا تتوفر بيانات فنية كافية</span>')+'</div></div></div><div><div class="breadth-card"><div class="subhead">اتساع السوق</div><div class="metric-grid"><div class="metric"><span class="metric-label">الأدوات المدروسة</span><b>'+esc(d.universe_size)+'</b></div><div class="metric"><span class="metric-label">العينة الفنية</span><b>'+esc(d.technical_sample)+'</b></div><div class="metric"><span class="metric-label">متوسط التغير</span><b>'+fmt(b.average_change_pct)+'%</b></div></div></div><div class="movers-card"><div class="subhead">الأقوى أداءً</div>'+moverList(d.leaders,"positive")+'</div><div class="movers-card"><div class="subhead">الأضعف أداءً</div>'+moverList(d.laggards,"negative")+'</div></div></div><p class="disclaimer">'+esc(d.study_scope||"")+' · مزود البيانات: '+esc(d.provider||"—")+'</p>';
 const benchmarks=(d.benchmarks||[]).map(x=>'<div class="benchmark-item"><div class="benchmark-head"><b>'+esc(x.symbol)+'</b><span class="benchmark-state">'+esc(({BOUNCE_IN_DOWNTREND:"ارتداد داخل هبوط",PULLBACK_IN_UPTREND:"تصحيح داخل صعود",DOWNTREND:"هابط",UPTREND:"صاعد",SHORT_TERM_BULLISH:"صاعد قصير",SHORT_TERM_BEARISH:"هابط قصير",MIXED:"متباين"})[x.state]||x.state)+'</span></div><div class="benchmark-tfs">'+(x.timeframes||[]).map(t=>'<span>'+esc(t.timeframe)+': <b>'+esc(names[t.direction]||t.direction)+'</b></span>').join("")+'</div><p>'+esc(x.narrative)+'</p></div>').join("");
 const related=d.related_market;
 const cross=related?'<div class="market-interpretation cross-market"><div><span>مقارنة السوق المقابل · '+esc(related.market==="crypto_spot"?"Spot":"Futures")+'</span><b>الاتجاه '+esc(names[related.direction]||related.direction)+' · صاعد '+esc(related.bullish_pct)+'% · هابط '+esc(related.bearish_pct)+'%</b></div><small>'+esc(related.universe_size)+' أداة · '+esc(related.provider)+'</small></div>':"";
 const summary='<div class="market-interpretation"><div><span>قراءة المحلل</span><b>'+esc(d.market_summary||d.message||"")+'</b></div><small>قوة الاستنتاج: '+esc(({HIGH:"مرتفعة",MODERATE:"متوسطة",LOW:"منخفضة"})[d.conviction]||"منخفضة")+'</small></div>';
 $("#study-results").insertAdjacentHTML("beforeend",summary+cross+(benchmarks?'<div class="benchmark-card"><div class="subhead">العملات القيادية — BTC / ETH / XRP</div><div class="benchmark-grid">'+benchmarks+'</div></div>':""));
 studyBias=bias;
 studyConviction=d.conviction||"LOW";
 studyComplete=d.data_status!=="unavailable"&&bias!=="UNAVAILABLE";
 const canHunt=studyComplete&&(bias==="BUY"||bias==="SELL");
 $("#opportunity-panel").setAttribute("aria-disabled",canHunt?"false":"true");
 $("#run-scan").disabled=!canHunt;
 $("#opportunity-lock").textContent=canHunt?"الدراسة مكتملة — البحث متاح":bias==="NEUTRAL"?"السوق متوازن — لا نطارد صفقة":"الدراسة غير كافية";
 status("اكتملت الدراسة · "+(names[bias]||bias),studyComplete);
 if(!canHunt)$("#opportunity-results").innerHTML='<div class="empty-result">نتيجة الدراسة لا تعطي انحيازاً واضحاً. لن نفتح صفقات عكس اتجاه السوق أو في سوق متوازن.</div>';
}
async function runStudy(){
 const btn=$("#run-study");btn.disabled=true;btn.textContent="جارٍ دراسة السوق…";status("جارٍ تحليل البيانات");
 $("#study-results").innerHTML='<div class="study-placeholder"><b>جارٍ تنفيذ الدراسة</b><span>تحليل اتساع السوق والفواصل الزمنية والسيولة…</span></div>';
 $("#run-scan").disabled=true;studyComplete=false;
 try{const r=await fetch("/api/study/"+encodeURIComponent(market),{cache:"no-store"});const d=await r.json();if(!r.ok)throw Error(d.message||d.error||"تعذر إجراء الدراسة");renderStudy(d);}
 catch(e){status("تعذرت الدراسة");$("#study-results").innerHTML='<div class="empty-result">'+esc(e.message)+'</div>';}
 finally{btn.disabled=false;btn.innerHTML='إعادة دراسة السوق <span>↗</span>';}
}
function renderSignals(d){
 const signals=(d.signals||[]).filter(x=>x.result&&x.result.direction===studyBias);
 if(!signals.length){$("#opportunity-results").innerHTML='<div class="empty-result">اكتمل البحث ولم تظهر فرصة تحقق شروط الدراسة والاتجاه والمخاطرة. الأفضل عدم الدخول على صفقة ضعيفة.</div>';return;}
 $("#opportunity-results").innerHTML='<div class="signal-grid">'+signals.map(x=>{const a=x.result||{},buy=a.direction==="BUY",side=buy?"شراء":"بيع",targets=a.targets||[];return '<article class="signal-card"><div class="signal-top"><b>'+esc(x.symbol)+'</b><span class="direction-pill '+(buy?"buy":"sell")+'">'+side+'</span></div><p class="signal-reason">'+esc(a.reason||"توافق فني مع انحياز السوق")+'</p><div class="levels"><div class="level"><span>الدخول</span><b>'+fmt(a.entry)+'</b></div><div class="level"><span>وقف الخسارة</span><b>'+fmt(a.stop)+'</b></div></div><div class="targets">'+[0,1,2].map((n)=>'<div class="level"><span>الهدف '+(n+1)+'</span><b>'+fmt(targets[n])+'</b></div>').join("")+'</div><p class="signal-reason">الفاصل '+esc(a.timeframe||d.timeframe)+' · الثقة '+esc(a.confidence)+'%</p></article>';}).join("")+'</div>';
}
async function runScan(){
 if(!studyComplete||!["BUY","SELL"].includes(studyBias))return;
 const btn=$("#run-scan");btn.disabled=true;btn.textContent="جارٍ البحث وفق الدراسة…";
 $("#opportunity-results").innerHTML='<div class="study-placeholder compact"><b>نبحث عن فرصة متوافقة</b><span>يتم فحص الرموز وفق انحياز السوق الذي حددته الدراسة.</span></div>';
 try{const url="/api/scan/"+encodeURIComponent(market)+"?timeframe="+encodeURIComponent(selectedTimeframe)+"&interval_hours=12&limit=40&study_bias="+encodeURIComponent(studyBias);const r=await fetch(url,{cache:"no-store"});const d=await r.json();if(!r.ok)throw Error(d.message||d.error||"تعذر البحث");renderSignals(d);}
 catch(e){$("#opportunity-results").innerHTML='<div class="empty-result">'+esc(e.message)+'</div>';}
 finally{btn.disabled=false;btn.innerHTML='أعد البحث وفق الدراسة <span>↗</span>';}
}
if($("#run-study"))$("#run-study").addEventListener("click",runStudy);
if($("#run-scan"))$("#run-scan").addEventListener("click",runScan);
$("#timeframe-buttons")?.addEventListener("click",e=>{const b=e.target.closest("button[data-timeframe]");if(!b)return;selectedTimeframe=b.dataset.timeframe;$("#timeframe-buttons").querySelectorAll("button").forEach(x=>x.classList.toggle("selected",x===b));});
$("#theme-toggle")?.addEventListener("click",()=>{document.body.classList.toggle("light");});
