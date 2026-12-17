// Isolated local-only automatic previews. No writes to original quotes or storage.
const get=id=>document.getElementById(id);
const tok=document.querySelector('meta[name="dashboard-token"]').content;
const providers={youtrip:'YouTrip Malaysia',wise:'Wise Malaysia',mastercard:'Mastercard',visa:'Visa',tng:'TNG Visa Card',gxbank:'GXBank Debit Card'};
const panel=get('localSandbox'), manual=get('quoteRows').closest('section');
manual.before(panel);
const txt={en:['Auto Quotes','Manual Quotes','Refresh All','Auto refresh','Waiting for applicable Sandbox responses…','Select different currencies and amount 0.01–100000 (max two decimals).','Sandbox only · no retail quotes · never ranked','Payment method','Fee','Effective rate','Received / billed amount'],zh:['自动报价','手动报价','全部刷新','自动刷新','正在查询适用 Sandbox 接口…','请选择不同货币及 0.01–100000 金额（最多两位小数）。','仅 Sandbox · 非零售报价 · 不参与排名','付款方式','手续费','有效汇率','到账 / 结算金额'],ms:['Sebut harga automatik','Sebut harga manual','Muat semula semua','Muat semula automatik','Menunggu respons Sandbox…','Pilih mata wang berlainan dan amaun 0.01–100000 (maks. dua perpuluhan).','Sandbox sahaja · bukan kadar runcit · tiada ranking','Kaedah pembayaran','Fi','Kadar efektif','Amaun diterima / dibilkan']};
const labels=()=>txt[get('language').value]||txt.en;
let generation=0,timer,active=false,pending=false,force=false,tab='auto',last=null;
const ctx=()=>{const spending=get('spendingMode').classList.contains('selected');return {source:get(spending?'to':'from').value,target:get(spending?'from':'to').value,amount:get('amount').value,date:get('date').value,mode:spending?'spending':'exchange'};};
const valid=c=>c.source!==c.target&&/^[A-Z]{3}$/.test(c.source)&&/^[A-Z]{3}$/.test(c.target)&&/^\d{1,6}(?:\.\d{1,2})?$/.test(c.amount)&&Number(c.amount)>=.01&&Number(c.amount)<=100000&&/^\d{4}-\d{2}-\d{2}$/.test(c.date);
const add=(parent,tag,text,cls)=>{const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;parent.append(el);return el;};
const formatNumber=(v,d=4)=>Number(v).toLocaleString('en-MY',{maximumFractionDigits:d});
const money=(v,c)=>`${formatNumber(v,2)} ${c}`;
const methodName=s=>s.replaceAll('_',' ');
const policyWords={
 en:{unavailable:'Issuer rate unavailable.',title:'Official fee policy',source:'Product disclosure',reviewed:'Verified through',effective:'Effective from',waiver:'Scheduled waiver end',notice:'Waiver subject to further notice',standard:'Published standard fee',unknown:'Fee unverified for this selection',wallet:'Wallet exchange fee',card:'Eligible cross-border card purchase fee',scope:'This disclosure covers eligible cross-border card purchases. Settlement rate, DCC, cashback and other charges may differ.',walletScope:'See the app for available pairs and rates. The policy covers wallet exchange only.'},
 zh:{unavailable:'暂无法获取发卡方汇率。',title:'官方费用政策',source:'产品披露文件',reviewed:'核实至',effective:'生效日',waiver:'计划豁免截止',notice:'豁免至另行通知',standard:'公布的标准手续费',unknown:'所选条件下的费用未核实',wallet:'钱包兑换手续费',card:'符合条件的跨境刷卡手续费',scope:'此披露适用于符合条件的跨境刷卡交易。实际结算汇率、DCC、返现和其他费用可能不同。',walletScope:'可兑换货币对和汇率以 App 为准。此政策适用于钱包兑换。'},
 ms:{unavailable:'Kadar pengeluar tidak tersedia.',title:'Dasar fi rasmi',source:'Pendedahan produk',reviewed:'Disahkan hingga',effective:'Berkuat kuasa',waiver:'Tarikh akhir pengecualian',notice:'Pengecualian sehingga notis selanjutnya',standard:'Fi standard yang diterbitkan',unknown:'Fi bagi pilihan ini belum disahkan',wallet:'Fi pertukaran dompet',card:'Fi pembelian kad rentas sempadan yang layak',scope:'Pendedahan ini untuk pembelian kad rentas sempadan yang layak. Kadar penyelesaian, DCC, pulangan tunai dan caj lain mungkin berbeza.',walletScope:'Semak pasangan mata wang dan kadar dalam aplikasi. Dasar ini untuk pertukaran dompet.'}
};
function renderIssuerPolicy(row, policy, lang){
 const words=policyWords[lang]||policyWords.en;
 add(row,'p',words.unavailable,'muted');
 const details=add(row,'details','');
 add(details,'summary',words.title);
 const feeType=policy.method==='wallet'?words.wallet:words.card;
 for(const product of policy.products||[]){
  const fee=product.fee_percent===null?words.unknown:`${feeType} ${product.fee_percent}%`;
  add(details,'p',`${product.product} · ${fee}`);
 }
 if(!policy.products)add(details,'p',policy.fee_label||words.unknown);
 const dates=[`${words.reviewed} ${policy.reviewed_on}`];
 if(policy.policy_date)dates.unshift(`${words.effective} ${policy.policy_date}`);
 if(policy.waiver_until)dates.push(`${words.waiver} ${policy.waiver_until}`);
 if(policy.waiver_until_notice && policy.fee_percent === '0')dates.push(words.notice);
 if(policy.standard_fee_percent)dates.push(`${words.standard} ${policy.standard_fee_percent}%`);
 add(details,'p',dates.join(' · '),'muted');
 if(policy.network)add(details,'p',policy.network,'muted');
 if(policy.wallet_currencies?.length)add(details,'p',policy.wallet_currencies.join(', '),'muted');
 add(details,'p',policy.method==='wallet'?words.walletScope:words.scope,'muted');
 const source=add(details,'a',`${words.source} ↗`);
 source.href=policy.source_url;
 source.target='_blank';
 source.rel='noopener noreferrer';
}
function expireDisplayedQuotes(result){
 let changed=false;
 for(const row of result.rows){
  if(row.status!=='SANDBOX'||Date.parse(row.display_until||row.quote?.expires_at)>Date.now())continue;
  row.status='EXPIRED';
  delete row.quote;
  changed=true;
 }
 return changed;
}
function render(result){
 const out=get('autoRows');out.replaceChildren();const t=labels(),c=result.context,lang=get('language').value;
 const words=lang==='zh'?{test:'测试报价',unavailable:'未接入 / 不适用',blocked:'请求受阻',error:'验证失败',review:'需复核',expired:'已过期',limit:'请求限制',amount:'支付 / 交易金额',rate:'原始汇率',fee:'手续费',effective:'有效汇率',receive:c.mode==='spending'?'结算金额（测试）':'换算 / 到账金额',unknown:'未核实',date:'生效日期',expiry:'报价有效期',diag:'测试已验证日期',notDate:'未报告'}:lang==='ms'?{test:'Ujian Sandbox',unavailable:'Tidak tersedia',blocked:'Disekat',error:'Ralat',review:'Semakan',expired:'Tamat tempoh',limit:'Had permintaan',amount:'Amaun',rate:'Kadar asal',fee:'Fi',effective:'Kadar efektif',receive:'Amaun hasil',unknown:'Belum disahkan',date:'Tarikh kadar',expiry:'Tamat tempoh',diag:'Uji tarikh terdahulu',notDate:'Tidak dilaporkan'}:{test:'Sandbox test',unavailable:'Unavailable',blocked:'Blocked',error:'Validation error',review:'Review required',expired:'Expired',limit:'Request limit',amount:'Source amount',rate:'Raw rate',fee:'Fee',effective:'Effective rate',receive:c.mode==='spending'?'Billing amount (test)':'Converted / received amount',unknown:'Unverified',date:'Effective date',expiry:'Quote expiry',diag:'Try verified test date',notDate:'Not reported'};
 const states={DISABLED:lang==='zh'?'已停用':lang==='ms'?'Dilumpuhkan':'Disabled',SANDBOX:words.test,UNAVAILABLE:words.unavailable,BLOCKED:words.blocked,ERROR:words.error,REVIEW:words.review,EXPIRED:words.expired,RATE_LIMIT:words.limit};
 const metric=(parent,label,value,cls='')=>{const e=add(parent,'div','',`quote-metric ${cls}`);add(e,'span',label);return add(e,'strong',value);};
 for(const r of result.rows){
  const row=add(out,'article','','auto-row'),head=add(row,'div','','quote-head'),title=add(head,'div','');add(title,'strong',providers[r.provider]);add(head,'span',states[r.status]||r.status,`quote-state state-${r.status.toLowerCase()}`);
  if(r.status!=='SANDBOX'){
   if(r.policy)renderIssuerPolicy(row,r.policy,lang);
   else add(row,'p',r.reason||states[r.status]||words.unavailable,'muted');
   if(r.diagnostic_date){
    const note=add(row,'p',`${words.diag}: ${r.diagnostic_date}. `,'muted');
    add(note,'a','API Management ↗').href='/api-management';
   }
   continue;
  }
  const q=r.quote;add(row,'p',q.product,'muted');const metrics=add(row,'div','','quote-metrics');metric(metrics,words.amount,money(c.amount,c.source));metric(metrics,words.rate,`1 ${c.source} = ${formatNumber(q.rate,8)} ${c.target}`);
  if(r.provider==='wise'){
   const receive=metric(metrics,words.receive,'','quote-primary'),fee=metric(metrics,words.fee,''),effective=metric(metrics,words.effective,'');
   const controls=add(row,'div','','quote-controls');const label=add(controls,'label',t[7]);const select=document.createElement('select');select.setAttribute('aria-label',t[7]);label.append(select);
   for(const [i,o] of q.options.entries()){const e=add(select,'option',`${methodName(o.pay_in)} / ${methodName(o.pay_out)}`);e.value=String(i);}
   const update=()=>{const o=q.options[Number(select.value)];receive.textContent=money(o.received,c.target);fee.textContent=`${money(o.fee,q.fee_currency)} (${formatNumber(Number(o.fee)/Number(c.amount)*100,3)}%)`;effective.textContent=`1 ${c.source} = ${formatNumber(o.effective_rate,8)} ${c.target}`;};select.addEventListener('change',update);update();
   const details=add(row,'details','');add(details,'summary',`${t[7]} · ${q.options.length}`);for(const o of q.options)add(details,'p',`${methodName(o.pay_in)} / ${methodName(o.pay_out)} · ${money(o.fee,q.fee_currency)} → ${money(o.received,c.target)}`,'muted');
   add(row,'p',`${words.expiry}: ${new Date(q.expires_at).toLocaleString('en-MY',{timeZone:'Asia/Kuching'})} MYT`,'muted');
  }else{metric(metrics,words.receive,money(q.received,c.target),'quote-primary');metric(metrics,words.fee,words.unknown);metric(metrics,words.date,q.rate_date==='not reported'?words.notDate:q.rate_date);add(row,'p',q.fee_note,'muted');}
 }
 get('autoFeedback').textContent=result.cached?'Cached Sandbox response (max 60s).':t[6];
}
function clear(){last=null;get('autoRows').replaceChildren();}
function schedule(explicit=false){generation++;clearTimeout(timer);clear();pending=false;force=false;const c=ctx();get('autoContext').textContent=`${c.amount} ${c.source} → ${c.target} · ${c.date} · ${c.mode}`;if(tab!=='auto'||(!get('autoEnabled').checked&&!explicit)){get('autoFeedback').textContent='Automatic requests paused.';return;}if(!valid(c)){get('autoFeedback').textContent=labels()[5];return;}get('autoFeedback').textContent=labels()[4];const g=generation;timer=setTimeout(()=>{if(g!==generation)return;pending=true;force=explicit;void drain();},explicit?0:800);}
async function drain(){if(active||!pending)return;pending=false;active=true;const g=generation,c=ctx(),refresh=force;force=false;try{const res=await fetch('/api/auto-quotes',{method:'POST',headers:{'Content-Type':'application/json','X-Dashboard-Token':tok},body:JSON.stringify({...c,refresh}),cache:'no-store',credentials:'same-origin',redirect:'error'});const data=await res.json();if(g!==generation)return;if(!res.ok||data.ok!==true)throw Error(data.message||'Request failed');const r=data.result;if(data.environment!=='sandbox'||data.publishable!==false||r.environment!=='sandbox'||r.publishable!==false||r.rankable!==false||r.context.source!==c.source||r.context.target!==c.target||Number(r.context.amount)!==Number(c.amount)||r.context.date!==c.date||r.context.mode!==c.mode||r.rows.length!==6||new Set(r.rows.map(x=>x.provider)).size!==6||r.rows.some(x=>!Object.hasOwn(providers,x.provider)||x.publishable!==false||x.rankable!==false))throw Error('Unexpected response provenance');last=r;expireDisplayedQuotes(r);render(r);}catch(e){if(g===generation)get('autoFeedback').textContent=e.message||'Request failed';}finally{active=false;if(pending)void drain();}}
function setTab(next){tab=next;get('autoTab').setAttribute('aria-pressed',String(tab==='auto'));get('manualTab').setAttribute('aria-pressed',String(tab==='manual'));get('autoContent').hidden=tab!=='auto';manual.hidden=tab!=='manual';schedule();}
function language(){const t=labels();get('autoTab').textContent=t[0];get('manualTab').textContent=t[1];get('autoRefresh').textContent=t[2];get('autoEnabledLabel').textContent=t[3];if(last)render(last);}
for(const id of ['from','to','date','amount'])for(const event of ['change','input'])get(id).addEventListener(event,()=>schedule());
for(const b of document.querySelectorAll('#swap,[data-mode],[data-days]'))b.addEventListener('click',()=>queueMicrotask(()=>schedule()));
get('language').addEventListener('change',language);get('autoTab').addEventListener('click',()=>setTab('auto'));get('manualTab').addEventListener('click',()=>setTab('manual'));get('autoRefresh').addEventListener('click',()=>schedule(true));get('autoEnabled').addEventListener('change',()=>schedule());
// Recheck absolute deadlines after tab suspension as well as on the timer.
const checkExpiry=()=>{if(last&&expireDisplayedQuotes(last))render(last);};
setInterval(checkExpiry,1000);
document.addEventListener('visibilitychange',checkExpiry);
language();setTab('auto');
export {ctx, tok, valid};
