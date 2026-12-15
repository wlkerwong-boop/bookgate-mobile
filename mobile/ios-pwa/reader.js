'use strict';
const el=id=>document.getElementById(id);
function put(parent,tag,text){
 const x=document.createElement(tag);
 if(text!==undefined)x.textContent=text;
 parent.append(x);return x;
}
const native=window.BookgateDevice;
const statusText=t=>{el('status').textContent=t};
const sites=[
 ['国内直达',[['国家图书馆','www.nlc.cn'],['书格','www.shuge.org'],['中国哲学书电子化计划','ctext.org/zh']]],
 ['海外书站 · 部分需自备网络或账号',[['古登堡','www.gutenberg.org'],['标准电子书','standardebooks.org'],['维基文库','zh.wikisource.org'],['好读','www.haodoo.net'],['开放图书馆','openlibrary.org'],['互联网档案馆','archive.org']]],
 ['代码托管平台公版组 · 源文件需另行整理',[['古登堡书库','github.com/GITenberg'],['标准电子书源码','github.com/standardebooks'],['开放教材','github.com/openstax'],['开放教科书','libretexts.org'],['大学教材','openstax.org']]]
];
for(const [h,links] of sites){
 put(el('sites'),'h3',h);
 for(const [name,url] of links){
  const a=put(el('sites'),'a',name);a.href='https://'+url;
  if(!native)a.target='_blank';a.rel='noopener noreferrer';
 }
}
const db=new Promise((ok,no)=>{
 const req=indexedDB.open('bookgate-study-12',1);
 req.onupgradeneeded=()=>req.result.createObjectStore('local');
 req.onsuccess=()=>ok(req.result);req.onerror=no;
});
async function store(k,v){
 const data=await db;
 return new Promise((ok,no)=>{
  const tx=data.transaction('local',v===undefined?'readonly':'readwrite');
  const box=tx.objectStore('local');
  const r=v===undefined?box.get(k):box.put(v,k);
  tx.oncomplete=()=>ok(r.result);tx.onabort=()=>no(Error('本机存储不足，暂停以免重复计费。'));
 });
}
let current='find',cs=[],base='',busy=false,paused=false,total=0,calls=0,output=null,project='';
const get=k=>store(base+':'+k),save=(k,v)=>store(base+':'+k,v);
function tab(t){
 current=t;
 document.querySelectorAll('[data-tab]').forEach(x=>{
  x.setAttribute('aria-pressed',String(x.dataset.tab===t));
  el(x.dataset.tab).hidden=x.dataset.tab!==t;
 });
 el('work').hidden=!['notes','map'].includes(t);
 window.scrollTo(0,0);
}
document.querySelectorAll('[data-tab]').forEach(x=>x.onclick=()=>tab(x.dataset.tab));
function lock(b){
 busy=b;
 for(const id of ['pick','start','translate','project','key','clearKey','saveKey'])el(id).disabled=b;
}
function safeError(e){
 const msg=e?.message||'';
 if(msg.includes('扫描版'))return '扫描版没有文字层，请换用文字版或电子书。';
 if(msg.includes('MiB'))return '文件过大，请选择不超过三十二兆的文件。';
 return /[一-龥]/.test(msg)&&!/[A-Za-z_]/.test(msg)?msg:'未能完成，请检查文件、网络或输入格式后重试。';
}
function showBill(stage,u){
 if(!u||!Number.isInteger(u.prompt_tokens)||!Number.isInteger(u.completion_tokens)){
  el('last').textContent='请求已返回，未取得用量，本次费用未知。';return;
 }
 const hit=u.prompt_cache_hit_tokens??u.prompt_tokens_details?.cached_tokens??0;
 const cost=(hit*.04+(u.prompt_tokens-hit)*2+u.completion_tokens*8)/10000;
 total+=cost;
 const row=stage+' · 输入 '+u.prompt_tokens+' / 输出 '+u.completion_tokens+' 词元 · 约 '+cost.toFixed(4)+' 分';
 el('last').textContent=row+' ｜ 会话 '+(++calls)+' 次，约 '+total.toFixed(4)+' 分';
 el('ledger').prepend(Object.assign(document.createElement('div'),{textContent:row}));
}
function auth(){
 if(!el('key').value.trim()){
  el('config').open=true;throw Error('请填写深度求索密钥。此前完成的章节可直接复用。');
 }
}
window.modelCall=async(stage,prompt,max_tokens,json)=>{
 auth();
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),150000);
 try{
  const res=await fetch('https://api.deepseek.com/chat/completions',{
   method:'POST',redirect:'error',signal:controller.signal,
   headers:{'Content-Type':'application/json',Authorization:'Bearer '+el('key').value.trim()},
   body:JSON.stringify({model:'deepseek-flash',messages:[{role:'user',content:prompt}],temperature:.2,thinking:{type:'disabled'},max_tokens,...(json?{response_format:{type:'json_object'}}:{})})
  });
  if(!res.ok)throw Error(({401:'密钥无效，请核对后重填。',403:'密钥没有访问权限。',402:'余额不足，请先检查账户余额。',429:'请求过于频繁，请稍后继续。'})[res.status]||'模型服务暂不可用，请稍后继续。');
  const r=await res.json();showBill(stage,r.usage);
  if(!r.choices?.[0]?.message?.content)throw Error('模型未返回正文，请重试。');
  return r.choices[0].message.content;
 }catch(e){
  if(e instanceof TypeError||e.name==='AbortError')throw Error('网络连接失败或超时，已完成部分可续跑。');
  throw e;
 }finally{clearTimeout(timer)}
};
function render(r){
 output=r;
 const p=el('paper'),g=el('graph');p.replaceChildren();g.replaceChildren();
 const button=put(p,'button','导出完整笔记');
 button.onclick=()=>{
  const text=Study.notes(cs,r);
  if(native){native.exportNote(text);return}
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
  a.download='读书笔记.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
 };
 put(p,'h3','一、提取');put(p,'p',r.map.thesis);
 cs.forEach((c,i)=>{
  put(p,'h4',c.title);
  for(const a of r.items.filter(a=>a.i===i)){
   put(p,'div',a.claim);const q=put(p,'blockquote',a.quote);
   if(a.translation)put(q,'div','译文：'+a.translation);
   put(q,'small','第'+a.p+'段');
  }
 });
 put(p,'h3','二、连接');put(p,'p','我的项目：'+r.project);
 if(r.plan.chapter)put(p,'small','依据《'+cs[r.plan.chapter-1].title+'》');
 put(p,'p',r.plan.link);put(p,'h3','三、转化');
 for(const a of r.plan.actions)put(p,'p',a);
 put(g,'div',el('title').textContent+'\n'+r.map.thesis).className='thesis';
 for(const b of r.map.groups){
  const d=put(g,'details');d.open=true;
  put(d,'summary',b.name+' · '+b.ids.length+' 章');
  for(const no of b.ids){
   const sub=put(d,'section');put(sub,'strong',cs[no-1].title);
   for(const a of r.items.filter(x=>x.i===no-1)){
    put(sub,'div',a.claim);
    const q=put(sub,'button',a.quote);
    put(q,'small',a.label+' · 第'+a.p+'段');
    q.onclick=()=>{el('passage').textContent=cs[no-1].title+' · 第'+a.p+'段\n'+cs[no-1].blocks[a.p-1];el('dialog').showModal()};
   }
  }
 }
 put(g,'h3','主题之间');
 for(const [x,y,t] of r.map.edges){
  const a=r.map.groups[x-1],b=r.map.groups[y-1];
  const line=put(g,'div');line.className='edge';
  put(line,'strong',a.name+' → '+b.name+' · '+t);
  put(line,'small',a.ids.map(i=>cs[i-1].title).join('、')+' ↔ '+b.ids.map(i=>cs[i-1].title).join('、'));
 }
}
async function load(book,restore=false){
 if(!book.chapters.length)throw Error('未读到正文，请换用文字版文件。');
 let chapters=book.chapters.map((c,i)=>({title:/[A-Za-z_]|\.x?html/i.test(c.title)?'第'+(i+1)+'章':c.title,blocks:c.blocks}));
 const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(chapters)));
 if(!restore)await store('latest',book);
 base=Array.from(new Uint8Array(digest)).join('-');cs=chapters;
 el('title').textContent=(/[a-zA-Z_]/.test(book.name.replace(/\.[^.]+$/,''))?'本机书籍':book.name.replace(/\.[^.]+$/,''))+' · '+cs.length+' 章';
 el('chapters').replaceChildren();el('paper').replaceChildren();el('graph').replaceChildren();
 el('clock').textContent='';el('meter').hidden=true;output=null;
 for(const c of cs){
  const d=put(el('chapters'),'details');put(d,'summary',c.title);
  d.ontoggle=()=>{if(d.open&&d.childElementCount===1)for(const b of c.blocks)put(d,'p',b)};
 }
 const r=await get('result');el('project').value=r?.project||'';
 if(r)render(r);
 if(!restore)tab('read');
 statusText((restore?'已恢复上次阅读':'已在本机导入')+'，'+cs.length+' 章。'+(r?'已恢复笔记与导图。':''));
}
el('pick').onclick=()=>native?native.pick():el('file').click();
el('file').onchange=async()=>{
 const f=el('file').files[0];if(!f)return;
 lock(true);statusText('正在本机读取…');
 try{await load({name:f.name,...await BookgateExtract.extract(f)})}
 catch(e){statusText(safeError(e))}finally{el('file').value='';lock(false)}
};
window.fromDevice=async(error)=>{
 if(error){statusText(error);lock(false);return}
 lock(true);
 try{await load(await (await fetch('/import.json')).json())}catch(e){statusText(safeError(e))}finally{lock(false)}
};
el('start').onclick=async()=>{
 if(!cs.length)return statusText('请先导入一本书。');
 if(busy)return;
 lock(true);paused=false;
 const start=Date.now();let step='',count=0,fresh=0;
 const draw=()=>{
  const elapsed=Math.floor((Date.now()-start)/1000);
  el('clock').textContent=step+' · 已完成 '+count+'/'+cs.length+' 章 · 已用 '+elapsed+' 秒 · 剩余约 '+(count?Math.ceil(elapsed*(cs.length-count)/count)+(count===cs.length?3:5)+' 秒':'估算中');
 };
 const timer=setInterval(draw,500);
 el('meter').hidden=false;el('pause').hidden=false;el('meter').max=cs.length;
 const before=calls;
 try{
  project=Study.chinese(el('project').value,100);
  if(output?.project!==project){el('paper').replaceChildren();el('graph').replaceChildren()}
  statusText('每完成一段就存到本机，暂停后可继续。');
  const r=await Study.study({cs,project,get,put:save,call:modelCall,stop:()=>paused,tick:(msg,n,all,t)=>{
   step=msg;count=n;el('meter').value=n;if(t&&!t.cached)fresh++;draw();
  }});
  await save('result',r);render(r);
  statusText(calls===before?'已复用本机结果，本次没有调用模型。':'笔记和导图已保存，可切换查看。');
 }catch(e){statusText(el('project').value.trim()?safeError(e):'请先填写一个具体的中文项目。')}
 finally{
  clearInterval(timer);el('clock').textContent='已完成 '+count+'/'+cs.length+' 章 · 用时 '+((Date.now()-start)/1000).toFixed(1)+' 秒 · 新提取 '+fresh+' 个分段';
  el('pause').hidden=true;lock(false);
 }
};
el('pause').onclick=()=>{paused=true;statusText('已停止安排新请求，正在保存已发出的结果。')};
el('translate').onclick=async()=>{
 lock(true);el('target').textContent='';
 try{
  auth();statusText('正在翻译和核验…');
  const r=await BookgateTranslate.run({source:el('source').value,terms:el('terms').value,direction:el('dir').value});
  el('target').textContent=r.text;statusText('译文已核验。');
 }catch(e){statusText(safeError(e))}finally{lock(false)}
};
el('clearKey').onclick=()=>{el('key').value='';if(native)native.saveKey('');statusText('已清除本页密钥。')};
if(native){
 el('tip').textContent='书籍与笔记保存在本机。';el('key').value=native.readKey();
 el('saveKey').hidden=false;el('saveKey').onclick=()=>statusText(native.saveKey(el('key').value.trim())?'已加密保存。':'保存失败，请重新输入。');
}else if('serviceWorker' in navigator)navigator.serviceWorker.register('./sw.js').catch(()=>statusText('离线缓存未就绪，请联网重开。'));
tab('find');
lock(true);
store('latest').then(b=>b&&load(b,true)).catch(()=>statusText('无法读取本机缓存，请检查存储空间。')).finally(()=>lock(false));
