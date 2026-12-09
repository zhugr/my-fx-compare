'use strict';
const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="dashboard-token"]').content;
const dictionaries = {
 en:{},
 zh:{title:'本地 API 测试台',subtitle:'测试供应商连接及换算响应。',theme:'切换主题',warning:'仅测试数据。不代表真实发卡行报价；不排名、不保存、不公开发布。',configuration:'本地配置',refresh:'刷新状态',configNote:'仅配置检查，尚不代表认证成功。',query:'Sandbox 汇率查询',provider:'供应商',amount:'来源金额',from:'来源货币',to:'目标货币',date:'请求日期',getRate:'查询 Sandbox 汇率',result:'查询结果',empty:'提交查询后显示验证结果。',resultNote:'Visa PUSH 和 Mastercard Enhanced 属于不同产品，不可作为实际刷卡汇率比较。',validation:'验证中心',validationNote:'离线测试不请求供应商；Sandbox 批量测试最多请求7次。',offline:'离线 · 8项',batch:'Sandbox · 14项',history:'Sandbox + 历史 · 15项',footer:'仅限本地开发 · 127.0.0.1 · 凭证仅在后端读取'},
 ms:{title:'Makmal API tempatan',subtitle:'Uji sambungan dan respons penukaran penyedia.',theme:'Tema',warning:'Data ujian sahaja. Tiada sebut harga sebenar, kedudukan, penyimpanan atau penerbitan awam.',configuration:'Konfigurasi tempatan',refresh:'Muat semula status',configNote:'Semakan konfigurasi sahaja, bukan pengesahan API.',query:'Pertanyaan Sandbox',provider:'Penyedia',amount:'Amaun sumber',from:'Daripada',to:'Kepada',date:'Tarikh diminta',getRate:'Dapatkan kadar Sandbox',result:'Hasil pertanyaan',empty:'Hantar pertanyaan untuk melihat hasil yang disahkan.',resultNote:'Visa PUSH dan Mastercard Enhanced ialah produk berbeza, bukan perbandingan kadar kad runcit.',validation:'Pusat pengesahan',validationNote:'Ujian luar talian tidak memanggil API. Ujian Sandbox sehingga 7 permintaan.',offline:'Luar talian · 8 ujian',batch:'Sandbox · 14 ujian',history:'Sandbox + sejarah · 15 ujian',footer:'Alat pembangunan tempatan · 127.0.0.1 · kelayakan kekal di pelayan'}
};
Object.assign(dictionaries.zh,{registryTitle:'供应商登记及请求策略',registryNote:'仅 Sandbox。正式环境、公开发布及自动排名保持禁止。',registrySave:'应用本次会话设置',registryRefresh:'刷新登记',registryScope:'开关及请求额度仅限本地 Dashboard 进程，重启后重置。命令行测试独立计算；额度统计预留请求，不代表收费。'});
Object.assign(dictionaries.ms,{registryTitle:'Daftar penyedia & dasar permintaan',registryNote:'Sandbox sahaja. Production, penerbitan awam dan ranking automatik kekal disekat.',registrySave:'Guna tetapan sesi',registryRefresh:'Muat semula daftar',registryScope:'Tetapan dan had permintaan untuk proses tempatan ini sahaja; mula semula menetapkannya semula. Ujian CLI berasingan. Had mengira percubaan, bukan caj.'});
const original = new Map(Array.from(document.querySelectorAll('[data-t]'),el=>[el,el.textContent]));
const currencyList = ['AUD','CNY','EUR','GBP','HKD','IDR','JPY','KRW','MYR','SGD','THB','USD'];
let busy = false;
function language(){const lang=$('language').value; document.documentElement.lang=lang; for(const [el,text] of original) if(el.isConnected) el.textContent=dictionaries[lang][el.dataset.t]||text; dateMode();}
function dateMode(){const visa=$('provider').value==='visa'; $('date').disabled=visa||busy; $('date').required=!visa;const messages={en:visa?'Visa effective date is not reported; historical input disabled.':'Default is a previously verified Sandbox date; availability varies.',zh:visa?'Visa 未返回生效日期，不支持历史日期查询。':'默认日期已在 Sandbox 验证；其他日期视供应商支持而定。',ms:visa?'Tarikh efektif Visa tidak dilaporkan.':'Tarikh lalai pernah disahkan dalam Sandbox.'};$('date-note').textContent=messages[$('language').value];}
function fillCurrencies(){for(const id of ['source','target'])for(const c of currencyList){const o=document.createElement('option');o.value=c;o.textContent=c;$(id).append(o);} $('source').value='JPY';$('target').value='MYR';}
function setBusy(value){busy=value;for(const el of document.querySelectorAll('button, #query-form input, #query-form select')) el.disabled=value; dateMode();}
function showFeedback(msg,cls=''){const node=$('feedback');node.textContent=msg;node.className=cls;}
async function post(path,data){const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Dashboard-Token':token},body:JSON.stringify(data),cache:'no-store',credentials:'same-origin',redirect:'error'});const obj=await res.json();if(!res.ok||obj.ok!==true)throw new Error(`${obj.category||'ERROR'}: ${obj.message||'Request failed'}`);if(obj.environment!=='sandbox'||obj.publishable!==false)throw new Error('Unexpected response provenance');return obj.result;}
async function run(fn){if(busy)return;setBusy(true);showFeedback('Working… / 处理中…','busy');try{await fn();showFeedback('Operation completed. / 操作完成。');}catch(err){showFeedback(err.message||'Request failed','error');}finally{try{await refreshBudget();}catch{$('registryBudget').textContent='Budget status unavailable; refresh registry.';}setBusy(false);}}
function add(parent,tag,text,cls){const el=document.createElement(tag);if(cls)el.className=cls;el.textContent=String(text);parent.append(el);return el;}
function renderQuote(q){if(q.publishable!==false)throw new Error('Invalid quote provenance');const node=$('quote');node.replaceChildren();add(node,'div',`${q.target_amount} ${q.target}`,'quote-amount');add(node,'div',`1 ${q.source} = ${q.rate_target_per_source} ${q.target}`,'quote-rate');const dl=document.createElement('dl');for(const [label,value] of [['Product',q.product],['Source amount',`${q.source_amount} ${q.source}`],['Requested date',q.requested_date],['Effective date',q.rate_date],['Fee context',q.fee_note],['Publishable','No']]){add(dl,'dt',label);add(dl,'dd',value);}node.append(dl);}
function renderReport(r){const n=$('report');n.replaceChildren();add(n,'div',`${r.complete_pass?'PASS':'INCOMPLETE / NOT PASS'} · ${r.counts.PASS}/${r.expected} passed · FAIL ${r.counts.FAIL} · BLOCKED ${r.counts.BLOCKED} · SKIP ${r.counts.SKIP}`,'summary');for(const row of r.checks){const e=document.createElement('div');e.className='check '+(row.status==='PASS'?'':'fail');add(e,'strong',row.status);const text=document.createElement('div');add(text,'div',row.name);add(text,'p',row.detail);e.append(text);n.append(e);}}
function showBudget(r){
 if(r.environment!=='sandbox'||r.production_enabled!==false||r.publishable!==false||r.rankable!==false)throw new Error('Unexpected registry policy');
 $('registryBudget').textContent=`Dashboard budget: ${r.budget.remaining}/${r.budget.limit} attempts remaining / ${r.budget.window_seconds}s · Production locked`;
}
async function refreshBudget(){showBudget(await post('/api/provider-registry',{}));}
function showRegistry(r){
 showBudget(r);
 const classes=$('registryClasses');classes.replaceChildren();for(const [key,value] of Object.entries(r.data_classes))add(classes,'p',`${key}: ${value}`,'small');
 const n=$('registryRows');n.replaceChildren();
 for(const p of r.providers){
  const row=add(n,'div','','registry-row');const label=add(row,'label','');
  const input=document.createElement('input');input.type='checkbox';input.checked=p.enabled;input.disabled=!p.connected;input.dataset.provider=p.id;label.append(input);label.append(document.createTextNode(' '+p.name));
  add(row,'strong',p.connected?(p.enabled?'Sandbox enabled':'Disabled'):'Not connected');
  add(row,'p',`${p.product} · ${p.quote_type} · ${p.source}`,'small');add(row,'p',`${p.date_support} · ${p.fee_context}`,'small');
 }
}
async function refreshRegistry(){showRegistry(await post('/api/provider-registry',{}));}
async function refresh(){const r=await post('/api/status',{});$('visa-status').textContent=r.providers.visa;$('mastercard-status').textContent=r.providers.mastercard;await refreshRegistry();}
$('registryRefresh').addEventListener('click',()=>run(refreshRegistry));
$('registrySave').addEventListener('click',()=>run(async()=>{const settings={};for(const el of $('registryRows').querySelectorAll('input[data-provider]'))if(!el.disabled)settings[el.dataset.provider]=el.checked;showRegistry(await post('/api/provider-settings',settings));}));
$('language').addEventListener('change',language);$('theme').addEventListener('click',()=>document.body.classList.toggle('dark'));$('provider').addEventListener('change',()=>{$('quote').replaceChildren();dateMode();});$('swap').addEventListener('click',()=>{const a=$('source').value;$('source').value=$('target').value;$('target').value=a;});$('refresh').addEventListener('click',()=>run(refresh));
$('query-form').addEventListener('submit',e=>{e.preventDefault();$('quote').replaceChildren();const data={provider:$('provider').value,source:$('source').value,target:$('target').value,amount:$('amount').value,date:$('provider').value==='visa'?null:$('date').value};run(async()=>renderQuote(await post('/api/query',data)));});
for(const [id,mode] of [['offline','offline'],['batch','sandbox'],['history','history']])$(id).addEventListener('click',()=>{if(mode!=='offline'&&!window.confirm('Run Sandbox API requests (test data only)? / 确认执行 Sandbox 请求？'))return;$('report').replaceChildren();run(async()=>renderReport(await post('/api/validate',{mode})));});
fillCurrencies();dateMode();run(refresh);

$('wiseBatch').addEventListener('click',()=>{if(!window.confirm('Run seven Wise Sandbox preview requests?'))return;run(async()=>{const r=await post('/api/wise-validation',{confirm:true});const n=$('wiseReport');n.replaceChildren();add(n,'strong',r.complete_pass?'PASS — 7/7':'INCOMPLETE / NOT PASS');for(const item of r.checks)add(n,'p',`${item.status} · ${item.name}`);});});
