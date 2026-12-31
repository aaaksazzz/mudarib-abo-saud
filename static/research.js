const $=s=>document.querySelector(s);
const market=document.body.dataset.market||"";
let studyComplete=false,studyBias="UNAVAILABLE",studyConviction="LOW",busy=false;
const names={BUY:"صاعد",SELL:"هابط",NEUTRAL:"متوازن",TIE:"تعادل",UNAVAILABLE:"غير متاح"};
const esc=v=>String(v??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=v=>v==null?"—":Number(v).toLocaleString("en-US",{maximumFractionDigits:6});
function status(message,ready=false){const el=$("#study-status");if(el){el.classList.toggle("ready",ready);el.querySelector("span").textContent=message;}}
function moverList(items,cls){return (items||[]).length?items.map(x=>'<div class="mover-line"><b>'+esc(x.symbol)+'</b><span class="'+cls+'">'+(x.change_pct>0?"+":"")+fmt(x.change_pct)+'%</span></div>').join(""):'<div class="mover-line">لا تتوفر بيانات كافية</div>';}
function renderStudy(d){
 const b=d.breadth||{},bias=d.market_direction||"UNAVAILABLE",cls=bias==="BUY"?"buy":bias==="SELL"?"sell":"neutral";
 const bars=Math.max(0,Math.min(100,Number(b.bullish_pct)||0)),flat=Math.max(0,Math.min(100,Number(b.neutral_pct)||0)),down=Math.max(0,100-bars-flat);
 const tfs=(d.timeframe_study||[]).map(x=>'<div class="tf-item '+(x.direction==="BUY"?"buy":x.direction==="SELL"?"sell":"")+'"><b>'+esc(x.timeframe)+'</b><small>'+esc(names[x.direction]||x.direction)+'</small><small>'+esc(x.analyzed)+' رمز</small></div>').join("");
 $("#study-results").innerHTML='<div class="study-grid"><div><div class="bias-card"><small>الانحياز العام للسوق</small><div class="bias-value '+cls+'">'+esc(names[bias]||bias)+'</div><div class="bias-note">'+esc(d.message||"")+'</div><div class="metric-grid"><div class="metric up"><span class="metric-label">صاعد</span><b>'+esc(b.bullish_pct)+'%</b></div><div class="metric down"><span class="metric-label">هابط</span><b>'+esc(b.bearish_pct)+'%</b></div><div class="metric"><span class="metric-label">متوازن</span><b>'+esc(b.neutral_pct)+'%</b></div></div><div class="breadth-bar"><i style="width:'+bars+'%"></i><i style="width:'+flat+'%"></i><i style="width:'+down+'%"></i></div></div><div class="timeframes-card"><div class="subhead">توافق الأطر الزمنية</div><div class="tf-grid">'+(tfs||'<span>لا تتوفر بيانات فنية كافية</span>')+'</div></div></div><div><div class="breadth-card"><div class="subhead">اتساع السوق</div><div class="metric-grid"><div class="metric"><span class="metric-label">الأدوات المدروسة</span><b>'+esc(d.universe_size)+'</b></div><div class="metric"><span class="metric-label">العينة الفنية</span><b>'+esc(d.technical_sample)+'</b></div><div class="metric"><span class="metric-label">متوسط التغير</span><b>'+fmt(b.average_change_pct)+'%</b></div></div></div><div class="movers-card"><div class="subhead">الأقوى أداءً</div>'+moverList(d.leaders,"positive")+'</div><div class="movers-card"><div class="subhead">الأضعف أداءً</div>'+moverList(d.laggards,"negative")+'</div></div></div><p class="disclaimer">'+esc(d.study_scope||"")+' · مزود البيانات: '+esc(d.provider||"—")+'</p>';
 const benchmarks=(d.benchmarks||[]).map(x=>'<div class="benchmark-item"><div class="benchmark-head"><b>'+esc(x.symbol)+'</b><span class="benchmark-state">'+esc(({BOUNCE_IN_DOWNTREND:"ارتداد داخل هبوط",PULLBACK_IN_UPTREND:"تصحيح داخل صعود",DOWNTREND:"هابط",UPTREND:"صاعد",SHORT_TERM_BULLISH:"صاعد قصير",SHORT_TERM_BEARISH:"هابط قصير",MIXED:"متباين"})[x.state]||x.state)+'</span></div><div class="benchmark-tfs">'+(x.timeframes||[]).map(t=>'<span>'+esc(t.timeframe)+': <b>'+esc(names[t.direction]||t.direction)+'</b></span>').join("")+'</div><p>'+esc(x.narrative)+'</p></div>').join("");
 const related=d.related_market,cross=related?'<div class="market-interpretation cross-market"><div><span>مقارنة السوق المقابل · '+esc(related.market==="crypto_spot"?"Spot":"Futures")+'</span><b>الاتجاه '+esc(names[related.direction]||related.direction)+' · صاعد '+esc(related.bullish_pct)+'% · هابط '+esc(related.bearish_pct)+'%</b></div><small>'+esc(related.universe_size)+' أداة · '+esc(related.provider)+'</small></div>':"";
 const summary='<div class="market-interpretation"><div><span>قرار اتجاه السوق</span><b>'+esc(names[bias]||bias)+' · '+esc(d.market_summary||d.message||"")+'</b><small>الأغلبية اليومية: '+esc(names[d.breadth_direction]||d.breadth_direction)+' · تأكيد الفواصل: '+esc(names[d.timeframe_majority]||d.timeframe_majority||names[d.technical_direction]||d.technical_direction)+'</small></div><small>قوة الاستنتاج: '+esc(({HIGH:"مرتفعة",MODERATE:"متوسطة",LOW:"منخفضة"})[d.conviction]||"منخفضة")+'</small></div>';
 $("#study-results").insertAdjacentHTML("beforeend",summary+cross+(benchmarks?'<div class="benchmark-card"><div class="subhead">العملات القيادية — BTC / ETH / XRP</div><div class="benchmark-grid">'+benchmarks+'</div></div>':""));
 studyBias=bias;studyConviction=d.conviction||"LOW";studyComplete=d.data_status!=="unavailable"&&bias!=="UNAVAILABLE";
}
function renderMovers(d){
 const target=$("#daily-movers-results"),count=$("#movers-count");
 if(!target)return;
 const currency=d.turnover_currency||"USD",compact=v=>new Intl.NumberFormat("en-US",{notation:"compact",maximumFractionDigits:2}).format(Number(v)||0);
 const row=x=>'<div class="daily-mover"><b>'+esc(x.symbol)+'</b><span class="'+(x.change_pct>0?"positive":"negative")+'">'+(x.change_pct>0?"+":"")+fmt(x.change_pct)+'%</span><small>'+fmt(x.price)+'</small><small>'+compact(x.quote_volume)+' '+esc(currency)+'</small></div>';
 const list=(items,cls,title)=>'<div class="daily-movers-list"><div class="subhead '+cls+'">'+title+' · '+items.length+'</div>'+(items.length?items.map(row).join(""):'<div class="mover-line">لا توجد أدوات مطابقة حالياً</div>')+'</div>';
 target.className="daily-movers-wrap";
 target.innerHTML='<div class="daily-movers-grid">'+list(d.gainers||[],"positive","الأكثر صعوداً")+list(d.losers||[],"negative","الأكثر هبوطاً")+list(d.unchanged||[],"","بدون تغير") +'</div><p class="disclaimer">الحد الأدنى للتداول اليومي: 1,000,000 '+esc(currency)+' · المصدر: '+esc(d.provider||"—")+' · الترتيب حسب نسبة التغير اليومية. '+((d.universe_coverage==="exchange_discovered")?"تغطية الرموز: الرموز النشطة المكتشفة من المنصة.":"تنبيه: الأسهم المعروضة من قائمة الرموز المتاحة حالياً، وليست جميع الشركات المدرجة في البورصة.")+'</p>';
 if(count)count.textContent=(d.total||0)+' أداة مؤهلة';
}
function renderSignals(d){
 const signals=(d.signals||[]).filter(x=>x.result&&x.result.direction===studyBias);
 if(!signals.length){$("#opportunity-results").innerHTML='<div class="empty-result">اكتمل التحليل الآلي ولم تظهر فرصة تستحق الدخول بعد استبعاد الإشارات الضعيفة أو المخالفة لاتجاه السوق. لن نخترع صفقة.</div>';return;}
 const x=signals[0],a=x.result||{},buy=a.direction==="BUY",targets=a.targets||[];
 $("#opportunity-results").innerHTML='<div class="signal-grid"><article class="signal-card"><div class="signal-top"><b>'+esc(x.symbol)+'</b><span class="direction-pill '+(buy?"buy":"sell")+'">'+(buy?"شراء":"بيع")+'</span></div><p class="signal-reason">'+esc(a.reason||"توافق فني مع انحياز السوق")+'</p><div class="levels"><div class="level"><span>الدخول</span><b>'+fmt(a.entry)+'</b></div><div class="level"><span>وقف الخسارة</span><b>'+fmt(a.stop)+'</b></div></div><div class="targets">'+[0,1,2].map(n=>'<div class="level"><span>الهدف '+(n+1)+'</span><b>'+fmt(targets[n])+'</b></div>').join("")+'</div><p class="signal-reason">الفاصل الذي اختاره المحرك: '+esc(a.timeframe||d.timeframe)+' · الثقة '+esc(a.confidence)+'%</p></article></div>';
}
async function requestJSON(url){
 let response;try{response=await fetch(url,{cache:"no-store",headers:{"Accept":"application/json"}});}catch(e){throw new Error("تعذر الاتصال بخادم التحليل. تحقق من اتصال الموقع بالخادم ثم أعد تحميل الصفحة.");}
 let data;try{data=await response.json();}catch(e){throw new Error("الخادم أعاد استجابة غير صالحة. حاول مرة أخرى.");}
 if(!response.ok)throw new Error(data.message||data.error||("فشل الطلب ("+response.status+")"));
 return data;
}
async function runAnalysis(){
 if(busy||!market)return;busy=true;
 const study=$("#study-results"),result=$("#opportunity-results");
 status("جارٍ دراسة السوق وتحليل البيانات");
 study.innerHTML='<div class="study-placeholder"><b>المحلل يدرس السوق الآن</b><span>اتساع السوق، السيولة، الزخم، الأطر الزمنية والرموز القيادية…</span></div>';
 result.innerHTML='<div class="study-placeholder compact"><b>البحث الآلي ينتظر نتيجة الدراسة</b><span>سيختار المحرك الفاصل والرمز تلقائياً بعد تحديد اتجاه السوق.</span></div>';
 try{
  const d=await requestJSON("/api/study/"+encodeURIComponent(market));renderStudy(d);
  try{const movers=await requestJSON("/api/movers/"+encodeURIComponent(market));renderMovers(movers);}catch(moverError){const box=$("#daily-movers-results");if(box)box.innerHTML="<div class=\\"empty-result\\">تعذر تحميل ترتيب الحركة اليومية: "+esc(moverError.message)+"</div>";}
  if(!studyComplete||!["BUY","SELL"].includes(studyBias)){
   status("اكتملت الدراسة · لا يوجد اتجاه حاسم",true);
   result.innerHTML='<div class="empty-result">السوق متوازن أو بياناته غير كافية. لا توجد صفقة؛ ننتظر وضوح الاتجاه بدلاً من فرض دخول.</div>';return;
  }
  status("اكتملت الدراسة · "+names[studyBias]+" · جارٍ اصطياد الفرصة",true);
  result.innerHTML='<div class="study-placeholder compact"><b>المحرك يختار الفاصل ويفحص الفرص</b><span>يبحث عن توافق الاتجاه مع التأكيد الفني وإدارة المخاطر.</span></div>';
  const scan=await requestJSON("/api/scan/"+encodeURIComponent(market)+"?timeframe=auto&interval_hours=12&limit=100");
  renderSignals(scan);
  status("اكتمل التحليل · "+names[studyBias],true);
 }catch(e){
  status("تعذر إكمال التحليل");
  const message='<div class="empty-result"><b>تعذر تحميل التقرير</b><br>'+esc(e.message)+'<br>تحقق من اتصال الخادم ثم أعد تحميل الصفحة.</div>';
  study.innerHTML=message;
  result.innerHTML=message;
 }
 finally{busy=false;}
}
if($("#run-analysis"))$("#run-analysis").addEventListener("click",runAnalysis);
$("#theme-toggle")?.addEventListener("click",()=>document.body.classList.toggle("light"));
if(market)runAnalysis();

let installPrompt=null;
window.addEventListener("beforeinstallprompt",event=>{event.preventDefault();installPrompt=event;const button=$("#install-app");if(button)button.hidden=false;});
$("#install-app")?.addEventListener("click",async()=>{if(!installPrompt)return;installPrompt.prompt();await installPrompt.userChoice;installPrompt=null;$("#install-app").hidden=true;});
if("serviceWorker" in navigator)window.addEventListener("load",()=>navigator.serviceWorker.register("/sw.js").catch(()=>{}));
