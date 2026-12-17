import {ctx, tok, valid} from './auto-quotes.js';

const node = id => document.getElementById(id);
const text = {
 en: {
  title:'Provider history', help:"Compare your own app quotes or settled transactions using the converter's date, currencies and amount.",
  method:'Payment method', evidence:'Observation source', wallet:'Wallet exchange', bank_transfer:'Bank transfer',
  card_purchase:'Card purchase', provider_quote:'Provider app quote', settled_transaction:'Settled transaction',
  load:'Compare saved observations', add:'Record an observation', product:'Product', save:'Save locally',
  observed:'Observed result', billed:'Observed amount billed', fee:'Separate fee', effective:'Effective rate', recorded:'Saved',
  feeHelp:'Enter an additional fee only if the observed amount excludes it and the fee is in the currency shown.',
  spendingFee:'The fee is added to the bill.', exchangeFee:'The fee is deducted from the proceeds.',
  confirm:'I observed these amounts in the provider app or on a settled transaction.',
  empty:'No matching observations.', saved:'Observation saved locally.',
  invalid:'Check the date, different currencies and positive amounts.',
  error:'Provider history is unavailable. Check the fields or try again.',
  truncated:'Showing the latest 50 saved observations for this selection.'
 },
 zh: {
  title:'平台汇率记录', help:'按转换器所选的日期、币种和金额，比较自己记录的 App 报价或已结算交易。',
  method:'支付方式', evidence:'记录来源', wallet:'钱包兑换', bank_transfer:'银行转账',
  card_purchase:'刷卡消费', provider_quote:'平台 App 报价', settled_transaction:'已结算交易',
  load:'比较已保存的记录', add:'新增记录', product:'产品', save:'保存到本机',
  observed:'实际到账金额', billed:'实际扣款金额', fee:'另计手续费', effective:'有效汇率', recorded:'保存时间',
  feeHelp:'仅当观察金额尚未计入该手续费，且手续费使用所示币种时，才填写另计手续费。',
  spendingFee:'手续费计入扣款总额。', exchangeFee:'手续费从到账金额中扣减。',
  confirm:'我在平台 App 或已结算交易中看到了这些金额。',
  empty:'暂无符合条件的记录。', saved:'记录已保存到本机。', invalid:'请检查日期、不同币种和正数金额。',
  error:'暂时无法读取或保存记录。请检查输入后重试。', truncated:'显示所选条件下最近保存的 50 条记录。'
 },
 ms: {
  title:'Sejarah penyedia', help:'Banding sebut harga aplikasi atau transaksi selesai anda mengikut tarikh, mata wang dan amaun penukar.',
  method:'Kaedah pembayaran', evidence:'Sumber rekod', wallet:'Pertukaran dompet', bank_transfer:'Pindahan bank',
  card_purchase:'Pembelian kad', provider_quote:'Sebut harga dalam aplikasi', settled_transaction:'Transaksi selesai',
  load:'Banding rekod disimpan', add:'Tambah rekod', product:'Produk', save:'Simpan pada peranti',
  observed:'Amaun diterima', billed:'Amaun dibilkan', fee:'Fi berasingan', effective:'Kadar efektif', recorded:'Disimpan',
  feeHelp:'Masukkan fi tambahan hanya jika amaun yang direkod belum mengambil kira fi itu dan mata wangnya sepadan.',
  spendingFee:'Fi ditambah pada bil.', exchangeFee:'Fi ditolak daripada amaun diterima.',
  confirm:'Saya melihat amaun ini dalam aplikasi penyedia atau transaksi yang selesai.',
  empty:'Tiada rekod sepadan.', saved:'Rekod disimpan pada peranti.', invalid:'Semak tarikh, mata wang dan amaun positif.',
  error:'Sejarah penyedia tidak tersedia. Semak butiran atau cuba lagi.', truncated:'Menunjukkan 50 rekod terbaharu bagi pilihan ini.'
 }
};
const products = {
 wallet: {youtrip_wallet:'YouTrip Malaysia'},
 bank_transfer: {wise_transfer:'Wise Malaysia'},
 card_purchase: {
  youtrip_card:'YouTrip Malaysia', wise_card:'Wise Malaysia', tng_everyday:'TNG Visa Everyday Card',
  tng_travel:'TNG Visa Travel Card', gxbank_card:'GX Debit Card'
 }
};
const myrBilled = ['tng_everyday', 'tng_travel', 'gxbank_card'];
const t = () => text[node('language').value] || text.en;
const selectOptions = (id, entries) => {
 const element = node(id), selected = element.value;
 element.replaceChildren(...Object.entries(entries).map(([key, label]) => new Option(label, key)));
 if(Object.hasOwn(entries, selected)) element.value = selected;
};
function syncProducts(target){
 const entries = Object.entries(products[node('historyMethod').value]);
 selectOptions('historyProduct', Object.fromEntries(entries.filter(([product]) => target === 'MYR' || !myrBilled.includes(product))));
}
let currentContext, revision = 0, result, feedback, busy = false;

function render(){
 const words = t();
 const list = node('providerHistoryRows');
 const message = feedback || (result && (result.truncated ? 'truncated' : result.rows.length ? '' : 'empty'));
 node('providerHistoryFeedback').textContent = words[message] || '';
 list.replaceChildren();
 if(!result)return;
 for(const row of result.rows){
  const item = document.createElement('li');
  const title = document.createElement('strong');
  title.textContent = `${row.name} · ${row.total} ${result.context.target}`;
  const detail = document.createElement('p');
  detail.className = 'muted';
  detail.textContent = `${words.effective} · 1 ${result.context.source} = ${row.effective_rate} ${result.context.target}`;
  if(row.separate_fee !== '0')detail.textContent += ` · ${words.fee} ${row.separate_fee} ${result.context.target}`;
  const recorded = new Date(row.recorded_at).toLocaleString(document.documentElement.lang, {timeZone:'Asia/Kuala_Lumpur'});
  detail.textContent += ` · ${words.recorded} ${recorded} MYT`;
  item.append(title, detail);
  list.append(item);
 }
}

function sync(){
 const words = t(), c = ctx();
 const methods = c.mode === 'spending' ? {card_purchase:words.card_purchase}
  : {wallet:words.wallet, bank_transfer:words.bank_transfer};
 selectOptions('historyMethod', methods);
 selectOptions('historyEvidence', {provider_quote:words.provider_quote, settled_transaction:words.settled_transaction});
 syncProducts(c.target);
 for(const element of node('providerHistory').querySelectorAll('[data-history]'))
  element.textContent = words[element.dataset.history];
 node('historyContext').textContent = `${c.date} · ${c.amount} ${c.source} → ${c.target}`;
 node('historyObservedLabel').textContent = `${c.mode === 'spending' ? words.billed : words.observed} (${c.target})`;
 node('historyFeeLabel').textContent = `${words.fee} (${c.target})`;
 node('historyFeeHelp').textContent = `${words.feeHelp} ${c.mode === 'spending' ? words.spendingFee : words.exchangeFee}`;
 const snapshot = JSON.stringify({...c, method:node('historyMethod').value, evidence:node('historyEvidence').value});
 if(snapshot !== currentContext){
  currentContext = snapshot;
  revision++;
  result = feedback = null;
  node('historyObserved').value = node('historyFee').value = '';
  node('historyConfirm').checked = false;
 }
 render();
}

async function request(save){
 if(busy)return;
 const context = JSON.parse(currentContext);
 if(!valid(context)){
  feedback = 'invalid';
  render();
  return;
 }
 const payload = {...context};
 if(save)Object.assign(payload, {
  product:node('historyProduct').value, observed_amount:node('historyObserved').value,
  separate_fee:node('historyFee').value || '0', confirm:node('historyConfirm').checked
 });
 const started = revision;
 busy = node('historyLoad').disabled = node('historySave').disabled = true;
 try{
  const response = await fetch(save ? '/api/provider-history/save' : '/api/provider-history', {
   method:'POST', headers:{'Content-Type':'application/json', 'X-Dashboard-Token':tok},
   body:JSON.stringify(payload), cache:'no-store', credentials:'same-origin', redirect:'error'
  });
  const data = await response.json();
  if(started !== revision)return;
  if(!response.ok || data.ok !== true || data.environment !== 'local_history' || data.publishable !== false)
   throw new Error('Invalid history response.');
  const received = data.result;
  if(Object.entries(context).some(([key,value]) => key === 'amount'
   ? Number(received.context.amount) !== Number(value) : received.context[key] !== value)
   || !received.rows.every(row => row.provenance === 'user_observation' && row.publishable === false))
   throw new Error('Invalid observation context or provenance.');
  result = received;
  feedback = save ? 'saved' : '';
  if(save)node('historyConfirm').checked = false;
 }catch{
  if(started === revision)feedback = 'error';
 }finally{
  busy = node('historyLoad').disabled = node('historySave').disabled = false;
  render();
 }
}

for(const id of ['language','from','to','date','amount','historyMethod','historyEvidence'])
 node(id).addEventListener('change',sync);
for(const id of ['amount','date'])node(id).addEventListener('input',sync);
for(const id of ['historyProduct','historyObserved','historyFee'])
 node(id).addEventListener('input',()=>{node('historyConfirm').checked=false;});
for(const control of document.querySelectorAll('#swap,[data-days],[data-mode]'))
 control.addEventListener('click',()=>queueMicrotask(sync));
node('historyLoad').addEventListener('click',()=>void request(false));
node('historyForm').addEventListener('submit',event=>{event.preventDefault();void request(true);});
sync();
node('providerHistory').hidden = false;
