const names={us_stocks:"الأسهم الأمريكية",us_futures:"العقود الأمريكية الآجلة",saudi:"السوق السعودي",forex_metals:"الفوركس والمعادن",crypto_spot:"كريبتو فوري",crypto_futures:"عقود كريبتو",options:"الأوبشن"};
const $=s=>document.querySelector(s);let current="us_stocks",busy=false;
function interval(){return Number(localStorage.getItem("stp-scan-interval:"+current)||12)}
function esc(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function number(value){return value==null?"—":esc(value)}
function render(d){
 const body=$("#rows"),status=$("#status"),trend=$("#trending");
 const signals=d.signals||[],popular=d.trending||[];
 const updated=d.next_scan_at?new Date(d.next_scan_at).toLocaleString("ar-SA"):"—";
 status.textContent=(d.data_status==="available"?"تم تحديث بيانات السوق":"حالة البيانات: "+(d.message||"بانتظار توفر البيانات"))+
  " · الفرص المكتملة: "+(d.count??signals.length)+(d.cached?" · آخر نتائج معتمدة":" · تحديث جديد")+
  (d.next_scan_at?" · التحديث القادم: "+updated:"");
 trend.innerHTML=popular.length?popular.map((x,i)=>'<div class="trend-item"><b>'+String(i+1)+'. '+esc(x.symbol)+'</b><span>مؤشر الاهتمام '+number(x.popularity_score)+'</span></div>').join(""):'لا توجد بيانات كافية لترتيب الفرص حالياً';
 body.innerHTML=signals.length?signals.map(x=>{
  const a=x.result||{};
  return '<tr><td><b>'+esc(x.symbol)+'</b><small>إشارة سوقية · '+esc(a.timeframe||"غير محدد")+'</small></td>'+
   '<td class="'+(a.direction==="BUY"?"positive":"negative")+'">'+(a.direction==="BUY"?"شراء":a.direction==="SELL"?"بيع":"—")+'</td>'+
   '<td>'+number(a.entry)+'</td><td>'+number(a.stop)+'</td><td>'+(a.targets||[]).map(number).join(" / ")+'</td></tr>';
 }).join(""):'<tr><td colspan="5">لا توجد توصيات مكتملة حالياً. ستظهر الفرص عند توفر شروط الدخول والأهداف ووقف الخسارة.</td></tr>';
}
async function load(){
 if(busy)return;busy=true;
 const body=$("#rows"),status=$("#status");body.innerHTML='<tr><td colspan="5">جاري تحديث فرص السوق…</td></tr>';
 try{
  const r=await fetch('/api/telegram/scan/'+current+'?interval_hours='+interval(),{cache:"no-store"});
  const d=await r.json();if(!r.ok)throw Error(d.error||"تعذر تحديث بيانات السوق");render(d);
 }catch(e){
  status.textContent="تعذر تحديث بيانات السوق: "+e.message;
  body.innerHTML='<tr><td colspan="5">تعذر جلب البيانات حالياً. حاول التحديث لاحقاً.</td></tr>';
 }finally{busy=false}
}
document.querySelectorAll("[data-market]").forEach(b=>b.addEventListener("click",()=>{
 document.querySelectorAll("[data-market]").forEach(x=>x.classList.remove("active"));
 b.classList.add("active");current=b.dataset.market;$("#market-title").textContent=names[current];$("#interval").value=String(interval());load();
}));
$("#interval").addEventListener("change",()=>{localStorage.setItem("stp-scan-interval:"+current,$("#interval").value);load()});
$("#refresh").addEventListener("click",load);$("#theme").addEventListener("click",()=>document.body.classList.toggle("light"));
$("#interval").value=String(interval());load();setInterval(()=>{if(!document.hidden)load()},60000);
