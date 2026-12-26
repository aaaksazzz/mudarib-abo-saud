const SCAN_INTERVAL=12*60*60*1000;
let current="us_stocks";
const names={us_stocks:"الأسهم الأمريكية",us_futures:"العقود الأمريكية الآجلة",saudi:"السوق السعودي",forex_metals:"الفوركس والمعادن",crypto_spot:"كريبتو فوري",crypto_futures:"عقود كريبتو",options:"الأوبشن"};
const $=s=>document.querySelector(s);
const cacheKey=()=>`stp-scan-v1:${current}:${$('#tf').value}`;
function readCache(){try{const raw=localStorage.getItem(cacheKey());return raw?JSON.parse(raw):null}catch{return null}}
function writeCache(data){try{localStorage.setItem(cacheKey(),JSON.stringify({savedAt:Date.now(),data}))}catch{}}
function countdown(savedAt){const left=Math.max(0,SCAN_INTERVAL-(Date.now()-savedAt));const h=Math.floor(left/3600000),m=Math.floor((left%3600000)/60000);return h? h+"س "+m+"د":m+"د"}
function render(d,savedAt,cached=false){
 const body=$("#rows"),status=$("#status");
 status.textContent='المصدر: '+(d.provider||"—")+' · فُحص: '+(d.scanned??0)+' · الصفقات: '+(d.count??0)+' · '+(d.message||"")+' · '+(cached?"نتائج محفوظة":"فحص جديد")+' · البحث القادم بعد '+countdown(savedAt);
 body.innerHTML=(d.signals||[]).length?d.signals.map(x=>{const a=x.result||{};return '<tr><td><b>'+x.symbol+'</b></td><td class="'+(a.direction==='BUY'?'positive':'negative')+'">'+(a.direction==='BUY'?'شراء':'بيع')+'</td><td>'+a.entry+'</td><td>'+a.stop+'</td><td>'+(a.targets||[]).join(' / ')+'</td></tr>'}).join(''):'<tr><td colspan="5">لا توجد صفقات مطابقة. تفاصيل الفحص: '+JSON.stringify(d.reasons||{})+'</td></tr>';
}
let busy=false;
async function load(){
 if(busy)return;
 const cached=readCache();
 if(cached&&cached.savedAt&&Date.now()-cached.savedAt<SCAN_INTERVAL){render(cached.data,cached.savedAt,true);return}
 busy=true;const body=$("#rows"),status=$("#status");
 body.innerHTML='<tr><td colspan="5">يبدأ الفحص التلقائي الآن…</td></tr>';
 status.textContent="يتم فحص السوق لأول مرة أو بعد اكتمال 12 ساعة";
 try{
  const r=await fetch('/api/scan/'+current+'?timeframe='+encodeURIComponent($('#tf').value)+'&limit=30',{cache:"no-store"});
  const d=await r.json();if(!r.ok)throw Error(d.error||"تعذر الفحص");
  const savedAt=Date.now();writeCache(d);render(d,savedAt,false);
 }catch(e){
  if(cached&&cached.data){render(cached.data,cached.savedAt,true);status.textContent+=' · تعذر التحديث؛ نعرض آخر نتيجة محفوظة'}
  else{status.textContent='تعذر الفحص: '+e.message;body.innerHTML='<tr><td colspan="5">تعذر جلب البيانات أو تحليلها؛ حاول عند توفر المصدر.</td></tr>'}
 }finally{busy=false}
}
document.querySelectorAll('[data-market]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-market]').forEach(x=>x.classList.remove('active'));b.classList.add('active');current=b.dataset.market;$('#market-title').textContent=names[current];load()}));
$('#refresh').addEventListener('click',load);
$('#tf').addEventListener('change',load);
$('#theme').addEventListener('click',()=>document.body.classList.toggle('light'));
document.addEventListener('click',async e=>{if(!e.target.matches('.analyze'))return;const s=e.target.dataset.symbol;const status=$('#status');status.textContent='جاري تحليل '+s;try{const r=await fetch('/api/signal/'+current+'/'+encodeURIComponent(s)+'?timeframe='+$('#tf').value,{cache:"no-store"});const d=await r.json();const a=d.result||{};status.textContent=a.status==='candidate'?s+' · '+a.direction+' · دخول '+a.entry+' · وقف '+a.stop+' · الأهداف '+(a.targets||[]).join(' / '):s+' · '+(a.reason||a.status||'لا توجد إشارة');}catch(err){status.textContent='تعذر التحليل؛ '+err.message}});
setInterval(()=>{const c=readCache();if(c&&Date.now()-c.savedAt>=SCAN_INTERVAL)load();else if(c&&c.data)render(c.data,c.savedAt,true)},30000);
load();