const names={us_stocks:"الأسهم الأمريكية",us_futures:"العقود الأمريكية الآجلة",saudi:"السوق السعودي",forex_metals:"الفوركس والمعادن",crypto_spot:"كريبتو فوري",crypto_futures:"عقود كريبتو",options:"الأوبشن"};
const $=s=>document.querySelector(s);let current="us_stocks",busy=false;
function interval(){return Number(localStorage.getItem("stp-telegram-interval:"+current)||12)}
function render(d){
 const body=$("#rows"),status=$("#status");
 status.textContent="المصدر: تيليجرام فقط · الرسائل المفحوصة: "+(d.scanned??"—")+" · الصفقات: "+(d.count??0)+" · "+(d.message||"")+(d.cached?" · نتائج محفوظة":" · فحص جديد")+(d.next_scan_at?" · الفحص القادم: "+new Date(d.next_scan_at).toLocaleString("ar-SA"):"");
 body.innerHTML=(d.signals||[]).length?d.signals.map(x=>{const a=x.result||{};return '<tr><td><b>'+x.symbol+'</b><small>'+x.source_channel+'</small></td><td class="'+(a.direction==="BUY"?"positive":"negative")+'">'+(a.direction==="BUY"?"شراء":"بيع")+'</td><td>'+a.entry+'</td><td>'+a.stop+'</td><td>'+(a.targets||[]).join(" / ")+'</td></tr>'}).join(""):'<tr><td colspan="5">'+(d.message||"لا توجد توصيات مكتملة من تيليجرام لهذا السوق")+'</td></tr>';
}
async function load(){
 if(busy)return;busy=true;
 const body=$("#rows"),status=$("#status");body.innerHTML='<tr><td colspan="5">جاري البحث في قنوات تيليجرام…</td></tr>';
 try{
  const r=await fetch('/api/telegram/scan/'+current+'?interval_hours='+interval(),{cache:"no-store"});
  const d=await r.json();if(!r.ok)throw Error(d.error||"تعذر فحص تيليجرام");render(d);
 }catch(e){status.textContent="تعذر البحث في تيليجرام: "+e.message;body.innerHTML='<tr><td colspan="5">تحقق من ربط حساب تيليجرام والقنوات وإعدادات الخدمة.</td></tr>'}
 finally{busy=false}
}
document.querySelectorAll("[data-market]").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll("[data-market]").forEach(x=>x.classList.remove("active"));b.classList.add("active");current=b.dataset.market;$("#market-title").textContent=names[current];$("#interval").value=String(interval());load()}));
$("#interval").addEventListener("change",()=>{localStorage.setItem("stp-telegram-interval:"+current,$("#interval").value);load()});
$("#refresh").addEventListener("click",load);
$("#theme").addEventListener("click",()=>document.body.classList.toggle("light"));
$("#interval").value=String(interval());
load();
setInterval(()=>{if(!document.hidden)load()},60000);
