"""Workspace App — Python backend, sync helpers, and bundled JS/SW sources."""

from __future__ import annotations

import base64
import functools
import gzip
import hashlib
import http.server
import json
import os
import posixpath
import random
import socketserver
import string
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
# Where saved data lives. Point WS_DATA_DIR at a persistent disk when you host the site.
DATA_DIR = Path(os.environ.get("WS_DATA_DIR") or APP_DIR)
DATA_FILE = DATA_DIR / "workspace_data.json"   # used when nobody has to sign in
USERS_DIR = DATA_DIR / "users"                  # one file per signed-in account
HTML_FILE = APP_DIR / "index.html"
SW_FILE = APP_DIR / "sw.js"

# NOTE: index.html and sw.js are the real, live sources. The two strings below are an older
# reference copy of them and are not used by the server.
APP_SCRIPT_JS = r"""
const $=s=>document.querySelector(s),uid=()=>Math.random().toString(36).slice(2,9);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ld=(k,d)=>{try{const v=localStorage.getItem(k);return v?JSON.parse(v):d}catch(e){return d}};
let tt;
function toast(m){const t=$('#toast');t.textContent=m;t.hidden=false;clearTimeout(tt);tt=setTimeout(()=>t.hidden=true,4500)}
function sv(k,v){try{localStorage.setItem(k,JSON.stringify(v));return true}catch(e){toast('Could not save. Browser storage is full or blocked. Try removing a scan.');return false}}
const CATS={college:'College',job:'Job',freelance:'Freelance and design',business:'My business'};
const PN={high:'High priority',med:'Medium priority',low:'Low priority'},PO={high:0,med:1,low:2};
const TYPES=['Certificate','Marksheet or transcript','Degree or diploma','Admission or ID card','Recommendation letter','Fee receipt','Other'];
const TAGS=['Important','Contacts','Study','Business','Ideas','Personal'];
const today=()=>{const d=new Date();return new Date(d-d.getTimezoneOffset()*6e4).toISOString().slice(0,10)};
const opts=(a,sel)=>a.map(x=>`<option${x===sel?' selected':''}>${esc(x)}</option>`).join('');
const seed=[['college','Submit pending assignments','high'],['college','Revise this week’s class notes and slides','med'],['college','Make a study plan for the next exam','high'],['college','Check fee, form and registration deadlines','med'],
['job','Reply to important emails and messages','high'],['job','Plan this week’s top three priorities','med'],['job','Update the daily or weekly work report','med'],['job','Prepare for upcoming meetings','low'],
['freelance','Follow up with clients on pending work','high'],['freelance','Send invoices for finished projects','high'],['freelance','Back up all project files','med'],['freelance','Add recent work to my portfolio','low'],
['business','Review sales, expenses and cash in hand','high'],['business','Pay bills, taxes and supplier dues','high'],['business','Follow up with customers and suppliers','med'],['business','Plan this week’s marketing and social posts','low']];
let tasks=ld('ws_tasks',null),docs=ld('ws_docs',[]),notes=ld('ws_notes',null);
if(!tasks){tasks=seed.map(([c,t,p])=>({id:uid(),c,t,p,due:'',done:false}));sv('ws_tasks',tasks)}
if(!notes){notes=[{id:uid(),t:'Welcome',b:'Keep anything important here: contacts, deadlines, ideas, reminders. Pin a note to keep it at the top.',g:'Important',pin:true,at:Date.now()}];sv('ws_notes',notes)}
let tf='all',showDone=true,ed=null,img='',en=null;

/* tabs */
const TAB_ORDER=['todo','docs','notes','social','skills'];
let _activeTab=null;
function tab(n){
  const prevIdx=TAB_ORDER.indexOf(_activeTab);
  const nextIdx=TAB_ORDER.indexOf(n);
  const isMobile=window.matchMedia('(max-width: 767px), (hover: none) and (pointer: coarse)').matches;
  const reduceMotion=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const animClass=isMobile?'tab-enter-mobile':(prevIdx!==-1&&nextIdx<prevIdx?'tab-enter-backward':'tab-enter-forward');

  TAB_ORDER.forEach(k=>{
    const el=$('#'+k);
    const isTarget=k===n;
    el.classList.remove('tab-enter-forward','tab-enter-backward','tab-enter-mobile');
    el.hidden=!isTarget;
    if(isTarget&&!reduceMotion){
      void el.offsetWidth;
      el.classList.add(animClass);
      el.addEventListener('animationend',()=>el.classList.remove(animClass),{once:true});
    }
  });
  document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-current',b.dataset.tab===n));
  _activeTab=n;
}

/* to-do */
function rt(){
const t0=today(),open=tasks.filter(x=>!x.done),over=open.filter(x=>x.due&&x.due<t0).length;
$('#stats').innerHTML=`<div><b>${open.length}</b><span>Open</span></div><div><b>${tasks.length-open.length}</b><span>Done</span></div><div class="${over?'bad':''}"><b>${over}</b><span>Overdue</span></div>`;
$('#tchips').innerHTML=[['all','All'],...Object.entries(CATS)].map(([k,v])=>`<button class="chip${tf===k?' on':''}" data-tf="${k}">${v}</button>`).join('')+`<label class="chk"><input type="checkbox" id="sd"${showDone?' checked':''}>Show completed</label>`;
const l=tasks.filter(x=>(tf==='all'||x.c===tf)&&(showDone||!x.done)).sort((a,b)=>a.done-b.done||PO[a.p]-PO[b.p]||(a.due||'9').localeCompare(b.due||'9'));
$('#tlist').innerHTML=l.length?l.map(x=>`<div class="task ${x.p}${x.done?' done':''}"><input type="checkbox" data-tg="${x.id}"${x.done?' checked':''} aria-label="Mark done"><div class="tb"><span>${esc(x.t)}</span><div class="meta"><span class="dot c-${x.c}">${CATS[x.c]}</span><span>${PN[x.p]}</span>${x.due?`<span class="${x.due<t0&&!x.done?'bad':''}">Due ${x.due}</span>`:''}</div></div><button class="x" data-dt="${x.id}" aria-label="Delete task">✕</button></div>`).join(''):'<p class="empty">No tasks here. Add one above.</p>'}
function addTask(){const t=$('#tt').value.trim();if(!t){toast('Type a task first.');return}
const n=[{id:uid(),c:$('#tc').value,t,p:$('#tp').value,due:$('#td').value,done:false},...tasks];if(!sv('ws_tasks',n))return;tasks=n;$('#tt').value='';$('#td').value='';if($('#td')._syncCustomDate)$('#td')._syncCustomDate();rt()}

/* documents */
const url=u=>/^https?:\/\//i.test(u)?u:'https://'+u;
function shrink(f){return new Promise((res,rej)=>{const r=new FileReader();r.onload=()=>{const i=new Image();i.onload=()=>{const s=Math.min(1,900/Math.max(i.width,i.height)),c=document.createElement('canvas');c.width=Math.round(i.width*s);c.height=Math.round(i.height*s);c.getContext('2d').drawImage(i,0,0,c.width,c.height);res(c.toDataURL('image/jpeg',.7))};i.onerror=rej;i.src=r.result};r.onerror=rej;r.readAsDataURL(f)})}
function showImg(){$('#dimgw').hidden=!img;if(img)$('#dpv').src=img}
function rd(){
const q=$('#dq').value.toLowerCase(),f=$('#dfil').value;
const l=docs.filter(x=>(f==='All types'||x.ty===f)&&(x.t+' '+x.inst+' '+x.ref+' '+x.note+' '+x.yr).toLowerCase().includes(q));
$('#dlist').innerHTML=l.length?l.map(x=>`<article class="doc"><div class="th">${x.img?`<img src="${x.img}" data-img alt="Scan of ${esc(x.t)}">`:'🎓'}</div><div class="db"><h3>${esc(x.t)}</h3><div class="meta"><span>${esc(x.ty)}</span>${x.inst?`<span>${esc(x.inst)}</span>`:''}${x.yr?`<span>${esc(x.yr)}</span>`:''}${x.ref?`<span>No. ${esc(x.ref)}</span>`:''}</div>${x.note?`<p>${esc(x.note)}</p>`:''}${x.link?`<p><a href="${esc(url(x.link))}" target="_blank" rel="noopener">Open file link</a></p>`:''}</div><div class="ac"><button data-de="${x.id}">Edit</button><button data-dd="${x.id}">Delete</button></div></article>`).join(''):`<p class="empty">${docs.length?'No documents match your search.':'No documents yet. Add your first certificate or marksheet above.'}</p>`}
function clearDoc(){ed=null;img='';['dt','din','dyr','dref','dlk','dno'].forEach(i=>$('#'+i).value='');$('#dfile').value='';$('#dty').selectedIndex=0;$('#dh').textContent='Add a document';$('#dsave').textContent='Save document';$('#dcan').hidden=true;showImg()}
function saveDoc(){const t=$('#dt').value.trim();if(!t){toast('Add a title for the document.');return}
const o={id:ed||uid(),t,ty:$('#dty').value,inst:$('#din').value.trim(),yr:$('#dyr').value.trim(),ref:$('#dref').value.trim(),link:$('#dlk').value.trim(),note:$('#dno').value.trim(),img};
const n=ed?docs.map(x=>x.id===ed?o:x):[o,...docs];if(!sv('ws_docs',n))return;docs=n;clearDoc();rd();toast('Document saved.')}
function editDoc(id){const x=docs.find(d=>d.id===id);if(!x)return;ed=id;img=x.img||'';$('#dt').value=x.t;$('#dty').value=x.ty;$('#din').value=x.inst;$('#dyr').value=x.yr;$('#dref').value=x.ref;$('#dlk').value=x.link;$('#dno').value=x.note;$('#dh').textContent='Edit document';$('#dsave').textContent='Update document';$('#dcan').hidden=false;showImg();$('#dh').scrollIntoView({behavior:'smooth'})}

/* notes */
function rn(){
const q=$('#nq').value.toLowerCase(),f=$('#nfil').value;
const l=notes.filter(x=>(f==='All tags'||x.g===f)&&(x.t+' '+x.b).toLowerCase().includes(q)).sort((a,b)=>b.pin-a.pin||b.at-a.at);
$('#nlist').innerHTML=l.length?l.map(x=>`<article class="note${x.pin?' pin':''}"><h3>${esc(x.t)}</h3><p class="body">${esc(x.b)}</p><footer><span>${esc(x.g)}</span><span>${new Date(x.at).toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'})}</span><span class="sp"></span><button data-np="${x.id}">${x.pin?'Unpin':'Pin'}</button><button data-ne="${x.id}">Edit</button><button data-nd="${x.id}">Delete</button></footer></article>`).join(''):`<p class="empty">${notes.length?'No notes match your search.':'No notes yet. Write your first one above.'}</p>`}
function clearNote(){en=null;$('#nt').value='';$('#nb').value='';$('#ng').selectedIndex=0;$('#nh').textContent='Write a note';$('#nsave').textContent='Save note';$('#ncan').hidden=true}
function saveNote(){const t=$('#nt').value.trim(),b=$('#nb').value.trim();if(!t&&!b){toast('Write a title or a note first.');return}
const old=notes.find(x=>x.id===en),o={id:en||uid(),t:t||'Untitled',b,g:$('#ng').value,pin:old?old.pin:false,at:old?old.at:Date.now()};
const n=en?notes.map(x=>x.id===en?o:x):[o,...notes];if(!sv('ws_notes',n))return;notes=n;clearNote();rn();toast('Note saved.')}

/* events */
function arm(b,fn,label){if(b.dataset.arm){fn();return}b.dataset.arm=1;b.textContent='Sure?';setTimeout(()=>{if(b.isConnected){delete b.dataset.arm;b.textContent=label}},3000)}
document.addEventListener('click',e=>{
const b=e.target.closest('button,[data-img],#lb');if(!b)return;const d=b.dataset;
if(b.id==='lb'||b.closest('#lb')){$('#lb').hidden=true;return}
if(d.tab)tab(d.tab);
else if(d.tf){tf=d.tf;rt()}
else if(d.dt){const n=tasks.filter(x=>x.id!==d.dt);if(sv('ws_tasks',n)){tasks=n;rt()}}
else if(d.de)editDoc(d.de);
else if(d.dd)arm(b,()=>{const n=docs.filter(x=>x.id!==d.dd);if(sv('ws_docs',n)){docs=n;rd()}},'Delete');
else if(d.img){$('#lb img').src=b.src;$('#lb').hidden=false}
else if(d.ne){const x=notes.find(n=>n.id===d.ne);if(!x)return;en=x.id;$('#nt').value=x.t;$('#nb').value=x.b;$('#ng').value=x.g;$('#nh').textContent='Edit note';$('#nsave').textContent='Update note';$('#ncan').hidden=false;$('#nh').scrollIntoView({behavior:'smooth'})}
else if(d.nd)arm(b,()=>{const n=notes.filter(x=>x.id!==d.nd);if(sv('ws_notes',n)){notes=n;rn()}},'Delete');
else if(d.np){const n=notes.map(x=>x.id===d.np?{...x,pin:!x.pin}:x);if(sv('ws_notes',n)){notes=n;rn()}}
else if(b.id==='tadd')addTask();
else if(b.id==='dsave')saveDoc();
else if(b.id==='dcan')clearDoc();
else if(b.id==='drm'){img='';$('#dfile').value='';resetUploadLabel();showImg()}
else if(b.id==='nsave')saveNote();
else if(b.id==='ncan')clearNote()});
document.addEventListener('click',e=>{if(e.target.matches('img[data-img]')){$('#lb img').src=e.target.src;$('#lb').hidden=false}});
document.addEventListener('change',e=>{
const t=e.target;
if(t.dataset.tg){tasks=tasks.map(x=>x.id===t.dataset.tg?{...x,done:t.checked}:x);sv('ws_tasks',tasks);rt()}
else if(t.id==='sd'){showDone=t.checked;rt()}
else if(t.id==='dfil')rd();else if(t.id==='nfil')rn();
else if(t.id==='dfile'){const f=t.files[0];if(!f)return;if(!f.type.startsWith('image/')){toast('Attach a photo or scan. For a PDF, paste its link instead.');t.value='';return}shrink(f).then(r=>{img=r;showImg()}).catch(()=>toast('Could not read that image.'))}});
$('#dq').oninput=rd;$('#nq').oninput=rn;
$('#tt').onkeydown=e=>{if(e.key==='Enter')addTask()};

/* init */
const setToday=()=>{$('#today').textContent=new Date().toLocaleDateString(undefined,{weekday:'long',day:'numeric',month:'long',year:'numeric'})};setToday();setInterval(setToday,60000);
$('#tc').innerHTML=Object.entries(CATS).map(([k,v])=>`<option value="${k}">${v}</option>`).join('');
$('#dty').innerHTML=opts(TYPES);$('#dfil').innerHTML=opts(['All types',...TYPES]);
$('#ng').innerHTML=opts(TAGS);$('#nfil').innerHTML=opts(['All tags',...TAGS]);

/* Custom coffee-themed select component (portal-backed for full-screen overlay) */
let _openSelectClose = null;

function enhanceSelect(sel){
  if(!sel || sel.dataset.csReady) return;
  sel.dataset.csReady='1';
  const wrap=document.createElement('div');
  wrap.className='c-select';
  sel.parentNode.insertBefore(wrap, sel);
  wrap.appendChild(sel);
  sel.classList.add('c-select-native');

  const trigger=document.createElement('button');
  trigger.type='button';
  trigger.className='c-select-trigger';
  trigger.setAttribute('aria-haspopup','listbox');
  trigger.setAttribute('aria-expanded','false');
  if(sel.getAttribute('aria-label')) trigger.setAttribute('aria-label', sel.getAttribute('aria-label'));

  const labelSpan=document.createElement('span');
  labelSpan.className='c-select-label';

  const arrow=document.createElementNS('http://www.w3.org/2000/svg','svg');
  arrow.setAttribute('viewBox','0 0 24 24');
  arrow.setAttribute('fill','none');
  arrow.setAttribute('stroke','currentColor');
  arrow.setAttribute('stroke-width','2.2');
  arrow.setAttribute('stroke-linecap','round');
  arrow.setAttribute('stroke-linejoin','round');
  arrow.classList.add('c-select-arrow');
  arrow.innerHTML='<polyline points="6 9 12 15 18 9"></polyline>';

  trigger.appendChild(labelSpan);
  trigger.appendChild(arrow);
  wrap.appendChild(trigger);

  const backdrop=document.createElement('div');
  backdrop.className='c-select-backdrop is-portal';

  const menu=document.createElement('div');
  menu.className='c-select-menu is-portal';
  menu.setAttribute('role','listbox');

  document.body.appendChild(backdrop);
  document.body.appendChild(menu);

  function positionMenu(){
    if(window.matchMedia('(max-width: 700px)').matches){
      menu.style.left='';
      menu.style.top='';
      menu.style.width='';
      return;
    }
    const r=trigger.getBoundingClientRect();
    menu.style.width=Math.max(r.width,160)+'px';
    menu.style.left=Math.min(r.left, window.innerWidth - Math.max(r.width,160) - 8)+'px';
    const spaceBelow=window.innerHeight - r.bottom - 12;
    if(spaceBelow < 180 && r.top > 200){
      menu.style.top=(r.top - Math.min(260, menu.scrollHeight||200) - 6)+'px';
    } else {
      menu.style.top=(r.bottom + 6)+'px';
    }
  }

  function sync(){
    const opts=[...sel.options];
    const cur=opts[sel.selectedIndex] || opts[0];
    labelSpan.textContent=cur ? cur.textContent : '';
    menu.innerHTML=opts.map((o,i)=>`<button type="button" role="option" class="c-select-opt${i===sel.selectedIndex?' active':''}" aria-selected="${i===sel.selectedIndex}" data-idx="${i}"><span>${esc(o.textContent)}</span><span class="ck">✓</span></button>`).join('');
  }

  function close(){
    wrap.classList.remove('open');
    backdrop.classList.remove('open');
    menu.classList.remove('open');
    trigger.setAttribute('aria-expanded','false');
    if(_openSelectClose===close) _openSelectClose=null;
  }

  function open(){
    if(_openSelectClose && _openSelectClose!==close) _openSelectClose();
    sync();
    positionMenu();
    wrap.classList.add('open');
    backdrop.classList.add('open');
    menu.classList.add('open');
    trigger.setAttribute('aria-expanded','true');
    _openSelectClose=close;
  }

  function toggle(){
    if(wrap.classList.contains('open')) close(); else open();
  }

  trigger.addEventListener('click',e=>{e.stopPropagation();toggle()});
  backdrop.addEventListener('click',e=>{e.stopPropagation();close()});
  menu.addEventListener('click',e=>{
    const opt=e.target.closest('.c-select-opt');
    if(!opt) return;
    e.stopPropagation();
    const idx=Number(opt.dataset.idx);
    if(sel.selectedIndex!==idx){
      sel.selectedIndex=idx;
      sel.dispatchEvent(new Event('change',{bubbles:true}));
    }
    sync();
    close();
  });
  sel.addEventListener('change',sync);
  window.addEventListener('resize',()=>{if(wrap.classList.contains('open')) positionMenu()},{passive:true});
  window.addEventListener('scroll',()=>{if(wrap.classList.contains('open')&&!window.matchMedia('(max-width: 700px)').matches) positionMenu()},{passive:true});
  sel._syncCustom=sync;
  sync();
}

function initCustomSelects(){
  ['#tc','#tp','#dty','#dfil','#ng','#nfil'].forEach(id=>enhanceSelect($(id)));
}
document.addEventListener('click',()=>{if(_openSelectClose) _openSelectClose()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&_openSelectClose) _openSelectClose()});


/* Custom coffee-themed date picker (replaces system date popup) */
let _openDateClose = null;
const CD_MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const CD_DOW = ['Su','Mo','Tu','We','Th','Fr','Sa'];

function enhanceDateInput(inp){
  if(!inp || inp.dataset.cdReady) return;
  inp.dataset.cdReady='1';
  const wrap=document.createElement('div');
  wrap.className='c-date-wrap';
  inp.parentNode.insertBefore(wrap, inp);
  wrap.appendChild(inp);
  inp.classList.add('c-date-native');

  const trigger=document.createElement('button');
  trigger.type='button';
  trigger.className='c-date-trigger is-empty';
  trigger.setAttribute('aria-haspopup','dialog');
  trigger.setAttribute('aria-expanded','false');
  if(inp.getAttribute('aria-label')) trigger.setAttribute('aria-label', inp.getAttribute('aria-label'));

  const labelSpan=document.createElement('span');
  const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');
  icon.setAttribute('viewBox','0 0 24 24');
  icon.setAttribute('fill','none');
  icon.setAttribute('stroke','currentColor');
  icon.setAttribute('stroke-width','2');
  icon.setAttribute('stroke-linecap','round');
  icon.setAttribute('stroke-linejoin','round');
  icon.classList.add('c-date-icon');
  icon.innerHTML='<rect x="3" y="4" width="18" height="18" rx="3"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line>';
  trigger.appendChild(labelSpan);
  trigger.appendChild(icon);
  wrap.appendChild(trigger);

  const backdrop=document.createElement('div');
  backdrop.className='c-date-backdrop';
  const modal=document.createElement('div');
  modal.className='c-date-modal';
  modal.setAttribute('role','dialog');
  modal.setAttribute('aria-label','Choose due date');
  document.body.appendChild(backdrop);
  document.body.appendChild(modal);

  let viewYear=new Date().getFullYear();
  let viewMonth=new Date().getMonth();

  function fmtLabel(val){
    if(!val) return 'Due date';
    const [y,m,d]=val.split('-').map(Number);
    const dt=new Date(y,m-1,d);
    return dt.toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'});
  }

  function sync(){
    const v=inp.value;
    labelSpan.textContent=fmtLabel(v);
    trigger.classList.toggle('is-empty', !v);
  }

  function render(){
    const t0=today();
    const selVal=inp.value;
    const first=new Date(viewYear, viewMonth, 1).getDay();
    const total=new Date(viewYear, viewMonth+1, 0).getDate();
    let daysHtml='';
    for(let i=0;i<first;i++) daysHtml+='<span class="cd-day is-empty"></span>';
    for(let d=1;d<=total;d++){
      const iso=`${viewYear}-${String(viewMonth+1).padStart(2,'0')}-${String(d).padStart(2,'0')}`;
      const cls='cd-day'+(iso===selVal?' is-selected':'')+(iso===t0?' is-today':'');
      daysHtml+=`<button type="button" class="${cls}" data-iso="${iso}">${d}</button>`;
    }
    modal.innerHTML=`
      <div class="cd-head">
        <button type="button" class="cd-nav" data-nav="-1" aria-label="Previous month">‹</button>
        <div class="cd-title">${CD_MONTHS[viewMonth]} ${viewYear}</div>
        <button type="button" class="cd-nav" data-nav="1" aria-label="Next month">›</button>
      </div>
      <div class="cd-weekdays">${CD_DOW.map(w=>`<span>${w}</span>`).join('')}</div>
      <div class="cd-days">${daysHtml}</div>
      <div class="cd-foot">
        <button type="button" data-act="clear">Clear</button>
        <button type="button" data-act="today">Today</button>
      </div>`;
  }

  function close(){
    wrap.classList.remove('open');
    backdrop.classList.remove('open');
    modal.classList.remove('open');
    trigger.setAttribute('aria-expanded','false');
    if(_openDateClose===close) _openDateClose=null;
  }

  function open(){
    if(_openSelectClose) _openSelectClose();
    if(_openDateClose && _openDateClose!==close) _openDateClose();
    if(inp.value){
      const [y,m]=inp.value.split('-').map(Number);
      viewYear=y; viewMonth=m-1;
    } else {
      const now=new Date();
      viewYear=now.getFullYear(); viewMonth=now.getMonth();
    }
    render();
    wrap.classList.add('open');
    backdrop.classList.add('open');
    modal.classList.add('open');
    trigger.setAttribute('aria-expanded','true');
    _openDateClose=close;
  }

  trigger.addEventListener('click',e=>{e.stopPropagation(); if(wrap.classList.contains('open')) close(); else open();});
  backdrop.addEventListener('click',e=>{e.stopPropagation(); close();});
  modal.addEventListener('click',e=>{
    e.stopPropagation();
    const nav=e.target.closest('[data-nav]');
    if(nav){
      viewMonth+=Number(nav.dataset.nav);
      if(viewMonth<0){viewMonth=11;viewYear--}
      if(viewMonth>11){viewMonth=0;viewYear++}
      render();
      return;
    }
    const day=e.target.closest('[data-iso]');
    if(day){
      inp.value=day.dataset.iso;
      inp.dispatchEvent(new Event('change',{bubbles:true}));
      sync();
      close();
      return;
    }
    const act=e.target.closest('[data-act]');
    if(act){
      inp.value=act.dataset.act==='today'?today():'';
      inp.dispatchEvent(new Event('change',{bubbles:true}));
      sync();
      close();
    }
  });
  inp.addEventListener('change',sync);
  inp._syncCustomDate=sync;
  sync();
}

document.addEventListener('keydown',e=>{if(e.key==='Escape'&&_openDateClose) _openDateClose()});


/* Cross-device export/import & sync code (merges by id so nothing is lost) */
function buildBackupPayload(){
  return {
    v: 1,
    exportedAt: new Date().toISOString(),
    tasks: ld('ws_tasks', []),
    docs: ld('ws_docs', []),
    notes: ld('ws_notes', []),
    social: getSocialData()
  };
}
function mergeById(existing, incoming, keyFn){
  const map = new Map();
  (existing || []).forEach(x => map.set(x.id, x));
  (incoming || []).forEach(x => {
    if(!x || !x.id) return;
    const prev = map.get(x.id);
    if(!prev) map.set(x.id, x);
    else if(keyFn) map.set(x.id, keyFn(prev, x));
    else map.set(x.id, x);
  });
  return [...map.values()];
}
function applyBackupPayload(payload){
  if(!payload || typeof payload !== 'object') return toast('Invalid backup data.');
  const nextTasks = mergeById(tasks, payload.tasks, (a,b) => (b.done ? b : a));
  const nextDocs  = mergeById(docs, payload.docs);
  const nextNotes = mergeById(notes, payload.notes, (a,b) => ((b.at||0) >= (a.at||0) ? b : a));
  const nextSocial = Object.assign({}, getSocialData(), payload.social || {});
  if(!sv('ws_tasks', nextTasks) || !sv('ws_docs', nextDocs) || !sv('ws_notes', nextNotes) || !sv('ws_social_v2', nextSocial)) return;
  tasks = nextTasks; docs = nextDocs; notes = nextNotes;
  rt(); rd(); rn(); rsocial();
  toast('Synced & merged data from backup.');
}
function encodeSyncCode(obj){
  const json = JSON.stringify(obj);
  const bytes = new TextEncoder().encode(json);
  let bin = '';
  for(let i=0;i<bytes.length;i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}
function decodeSyncCode(code){
  const bin = atob(code.trim());
  const bytes = new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++) bytes[i] = bin.charCodeAt(i);
  return JSON.parse(new TextDecoder().decode(bytes));
}
$('#syncExportBtn').onclick = () => {
  const blob = new Blob([JSON.stringify(buildBackupPayload(), null, 2)], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'workspace-backup-' + today() + '.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href), 1500);
  toast('Backup downloaded.');
};
$('#syncImportFile').onchange = e => {
  const f = e.target.files && e.target.files[0];
  if(!f) return;
  const r = new FileReader();
  r.onload = () => {
    try{ applyBackupPayload(JSON.parse(r.result)); }
    catch(err){ toast('Could not read backup JSON.'); }
    e.target.value = '';
  };
  r.readAsText(f);
};
$('#syncCodeBtn').onclick = () => {
  const dr = $('#syncDrawer');
  dr.hidden = !dr.hidden;
  if(!dr.hidden) $('#syncCodeBox').focus();
};
$('#syncCloseBtn').onclick = () => { $('#syncDrawer').hidden = true; };
$('#syncGenBtn').onclick = () => {
  const code = encodeSyncCode(buildBackupPayload());
  const box = $('#syncCodeBox');
  box.value = code;
  box.select();
  if(navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(code).then(()=>toast('Sync code copied to clipboard.')).catch(()=>toast('Sync code generated.'));
  } else {
    toast('Sync code generated.');
  }
};
$('#syncApplyBtn').onclick = () => {
  try{
    const payload = decodeSyncCode($('#syncCodeBox').value);
    applyBackupPayload(payload);
    $('#syncDrawer').hidden = true;
    $('#syncCodeBox').value = '';
  } catch(err){
    toast('Invalid sync code.');
  }
};


function setUploadLabel(name, isAttached){
  const el=$('#dfileName'), hint=$('#dfileHint');
  if(el) el.textContent=name||'Choose document photo or scan';
  if(hint) hint.textContent=isAttached?'Scan attached • Tap to replace':'JPG, PNG, or WEBP • Tap or drag to attach';
}
function resetUploadLabel(){setUploadLabel('Choose document photo or scan',false)}
const _origClearDoc = clearDoc;
clearDoc = function(){_origClearDoc();resetUploadLabel();};
const _origEditDoc = editDoc;
editDoc = function(id){_origEditDoc(id);const x=docs.find(d=>d.id===id);if(x&&x.img)setUploadLabel(x.t+' (saved scan)',true);else resetUploadLabel();};
(function(){
  const drop=$('#duploadDrop'), inp=$('#dfile');
  if(!drop||!inp) return;
  ['dragenter','dragover'].forEach(ev=>drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.add('is-drag')}));
  ['dragleave','drop'].forEach(ev=>drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.remove('is-drag')}));
  drop.addEventListener('drop',e=>{
    const f=e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files[0];
    if(!f) return;
    if(!f.type.startsWith('image/')){toast('Attach a photo or scan. For a PDF, paste its link instead.');return}
    setUploadLabel(f.name,true);
    shrink(f).then(r=>{img=r;showImg()}).catch(()=>toast('Could not read that image.'));
  });
  inp.addEventListener('change',()=>{
    const f=inp.files&&inp.files[0];
    if(f&&f.type.startsWith('image/')) setUploadLabel(f.name,true);
  });
})();


/* Social hub: 5 separate form panels (YouTube, Instagram, Facebook, Snapchat, TikTok) */
const SOCIALS = [
  {
    id: 'youtube',
    num: 1,
    name: 'YouTube',
    subtitle: 'Channel, handle, and notes',
    bg: 'linear-gradient(135deg,#ff3b30,#cc0000)',
    iconUrl: 'https://cdn.simpleicons.org/youtube/ffffff',
    fallbackSvg: '<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M23.5 6.2a3 3 0 0 0-2.1-2.1C19.5 3.5 12 3.5 12 3.5s-7.5 0-9.4.6A3 3 0 0 0 .5 6.2 31.4 31.4 0 0 0 0 12a31.4 31.4 0 0 0 .5 5.8 3 3 0 0 0 2.1 2.1c1.9.6 9.4.6 9.4.6s7.5 0 9.4-.6a3 3 0 0 0 2.1-2.1A31.4 31.4 0 0 0 24 12a31.4 31.4 0 0 0-.5-5.8zM9.6 15.6V8.4l6.3 3.6-6.3 3.6z"/></svg>',
    titlePh: 'e.g. Main channel, Shorts studio',
    handlePh: '@handle',
    linkPh: 'https://youtube.com/@handle',
    defaultWeb(handle){ const h = handle.replace(/^@/,''); return h ? 'https://www.youtube.com/@'+encodeURIComponent(h) : ''; },
    appUrl(web, handle){ const h = handle.replace(/^@/,''); return h ? 'vnd.youtube://www.youtube.com/@'+encodeURIComponent(h) : 'vnd.youtube://'+web.replace(/^https?:\/\//i,''); }
  },
  {
    id: 'instagram',
    num: 2,
    name: 'Instagram',
    subtitle: 'Profile, username, and notes',
    bg: 'linear-gradient(135deg,#f58529,#dd2a7b 55%,#8134af)',
    iconUrl: 'https://cdn.simpleicons.org/instagram/ffffff',
    fallbackSvg: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="2" width="20" height="20" rx="5"/><circle cx="12" cy="12" r="4"/></svg>',
    titlePh: 'e.g. Personal profile, Design page',
    handlePh: '@username',
    linkPh: 'https://instagram.com/username',
    defaultWeb(handle){ const h = handle.replace(/^@/,''); return h ? 'https://www.instagram.com/'+encodeURIComponent(h) : ''; },
    appUrl(web, handle){ const h = handle.replace(/^@/,''); return h ? 'instagram://user?username='+encodeURIComponent(h) : 'instagram://app'; }
  },
  {
    id: 'facebook',
    num: 3,
    name: 'Facebook',
    subtitle: 'Profile, page, and notes',
    bg: 'linear-gradient(135deg,#2d88ff,#1877f2)',
    iconUrl: 'https://cdn.simpleicons.org/facebook/ffffff',
    fallbackSvg: '<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M13.5 22v-8.2h2.8l.4-3.2h-3.2V8.5c0-.9.3-1.6 1.6-1.6h1.7V4c-.3 0-1.3-.1-2.5-.1-2.5 0-4.2 1.5-4.2 4.3v2.4H7.5v3.2h2.8V22h3.2z"/></svg>',
    titlePh: 'e.g. Personal account, Business page',
    handlePh: 'username or ID',
    linkPh: 'https://facebook.com/username',
    defaultWeb(handle){ const h = handle.replace(/^@/,''); return h ? 'https://www.facebook.com/'+encodeURIComponent(h) : ''; },
    appUrl(web){ return 'fb://facewebmodal/f?href='+encodeURIComponent(web); }
  },
  {
    id: 'snapchat',
    num: 4,
    name: 'Snapchat',
    subtitle: 'Add link, username, and notes',
    bg: 'linear-gradient(135deg,#ffe600,#f7c600)',
    iconUrl: 'https://cdn.simpleicons.org/snapchat/392519',
    fallbackSvg: '<svg viewBox="0 0 24 24" width="22" height="22" fill="#392519"><circle cx="12" cy="12" r="9"/></svg>',
    titlePh: 'e.g. Snapcode profile',
    handlePh: 'username',
    linkPh: 'https://snapchat.com/add/username',
    defaultWeb(handle){ const h = handle.replace(/^@/,''); return h ? 'https://www.snapchat.com/add/'+encodeURIComponent(h) : ''; },
    appUrl(web, handle){ const h = handle.replace(/^@/,''); return h ? 'snapchat://add/'+encodeURIComponent(h) : 'snapchat://'; }
  },
  {
    id: 'tiktok',
    num: 5,
    name: 'TikTok',
    subtitle: 'Profile, handle, and notes',
    bg: 'linear-gradient(135deg,#1f1f24,#000000)',
    iconUrl: 'https://cdn.simpleicons.org/tiktok/ffffff',
    fallbackSvg: '<svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor"><path d="M19.6 6.4a4.8 4.8 0 0 1-3.1-4.1V2h-3.2v13.8a2.7 2.7 0 1 1-2.7-2.7c.3 0 .6 0 .8.1V10a6 6 0 1 0 5 5.9V8.8a8 8 0 0 0 4.6 1.5V7.1c-.5 0-1-.2-1.4-.7z"/></svg>',
    titlePh: 'e.g. Creator profile',
    handlePh: '@username',
    linkPh: 'https://tiktok.com/@username',
    defaultWeb(handle){ const h = handle.replace(/^@/,''); return h ? 'https://www.tiktok.com/@'+encodeURIComponent(h) : ''; },
    appUrl(web, handle){ const h = handle.replace(/^@/,''); return h ? 'snssdk1233://user/profile/'+encodeURIComponent(h) : 'tiktok://'; }
  }
];

function getSocialData(){
  const v2 = ld('ws_social_v2', null);
  if(v2 && typeof v2 === 'object') return v2;
  const legacy = ld('ws_social', {});
  const migrated = {};
  Object.keys(legacy || {}).forEach(k => {
    migrated[k] = { title:'', handle:'', link: legacy[k] || '', notes:'' };
  });
  return migrated;
}

function resolveSocialWeb(cfg, entry){
  const rawLink = (entry.link || '').trim();
  if(rawLink) return /^https?:\/\//i.test(rawLink) ? rawLink : 'https://' + rawLink.replace(/^\/+/, '');
  return cfg.defaultWeb((entry.handle || '').trim());
}

function openSocialApp(id){
  const cfg = SOCIALS.find(x => x.id === id);
  const data = getSocialData();
  const entry = data[id] || {};
  const web = resolveSocialWeb(cfg, entry);
  if(!cfg || !web){ toast('Add a link or username first.'); return; }
  const app = cfg.appUrl(web, (entry.handle || '').trim());
  const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
  if(isMobile && app){
    const start = Date.now();
    window.location.href = app;
    setTimeout(() => {
      if(Date.now() - start < 2200 && document.visibilityState === 'visible'){
        window.open(web, '_blank', 'noopener');
      }
    }, 900);
  } else {
    window.open(web, '_blank', 'noopener');
  }
}

function rsocial(){
  const wrap = $('#socialSections');
  if(!wrap) return;
  const data = getSocialData();
  SOCIALS.forEach(cfg => {
    const panel = wrap.querySelector(`[data-soc="${cfg.id}"]`);
    if(!panel) return;
    const entry = data[cfg.id] || { title:'', handle:'', link:'', notes:'' };
    const web = resolveSocialWeb(cfg, entry);
    const sub = panel.querySelector(`[data-soc-sub="${cfg.id}"]`);
    if(sub) sub.textContent = web ? web : cfg.subtitle;
    const ti = panel.querySelector(`[data-soc-title="${cfg.id}"]`);
    const hi = panel.querySelector(`[data-soc-handle="${cfg.id}"]`);
    const li = panel.querySelector(`[data-soc-link="${cfg.id}"]`);
    const ni = panel.querySelector(`[data-soc-notes="${cfg.id}"]`);
    if(ti) ti.value = entry.title || '';
    if(hi) hi.value = entry.handle || '';
    if(li) li.value = entry.link || '';
    if(ni) ni.value = entry.notes || '';
    const openBtn = panel.querySelector(`[data-soc-open="${cfg.id}"]`);
    if(openBtn) openBtn.classList.toggle('is-disabled', !web);
    let clrBtn = panel.querySelector(`[data-soc-clr="${cfg.id}"]`);
    const hasAny = Boolean(entry.title || entry.handle || entry.link || entry.notes);
    if(hasAny && !clrBtn){
      clrBtn = document.createElement('button');
      clrBtn.type = 'button';
      clrBtn.className = 'soc-clear-btn';
      clrBtn.dataset.socClr = cfg.id;
      clrBtn.textContent = 'Clear';
      panel.querySelector('.soc-footer').appendChild(clrBtn);
    } else if(!hasAny && clrBtn){
      clrBtn.remove();
    }
  });
}
document.addEventListener('error', e => {
  const imgEl = e.target;
  if(imgEl && imgEl.matches && imgEl.matches('img[data-soc-fallback]')){
    const cfg = SOCIALS.find(x => x.id === imgEl.dataset.socFallback);
    if(cfg && cfg.fallbackSvg){
      const holder = document.createElement('span');
      holder.innerHTML = cfg.fallbackSvg;
      if(holder.firstElementChild) imgEl.replaceWith(holder.firstElementChild);
    }
  }
}, true);

document.addEventListener('click', e => {
  const saveBtn = e.target.closest('[data-soc-save]');
  if(saveBtn){
    const id = saveBtn.dataset.socSave;
    const data = getSocialData();
    data[id] = {
      title: ($(`[data-soc-title="${id}"]`)?.value || '').trim(),
      handle: ($(`[data-soc-handle="${id}"]`)?.value || '').trim(),
      link: ($(`[data-soc-link="${id}"]`)?.value || '').trim(),
      notes: ($(`[data-soc-notes="${id}"]`)?.value || '').trim()
    };
    if(sv('ws_social_v2', data)){ rsocial(); toast('Saved.'); }
    return;
  }
  const openBtn = e.target.closest('[data-soc-open]');
  if(openBtn){ openSocialApp(openBtn.dataset.socOpen); return; }
  const clrBtn = e.target.closest('[data-soc-clr]');
  if(clrBtn){
    const id = clrBtn.dataset.socClr;
    const data = getSocialData();
    delete data[id];
    if(sv('ws_social_v2', data)){ rsocial(); toast('Cleared.'); }
  }
});

initCustomSelects();
enhanceDateInput($('#td'));
tab('todo');rt();rd();rn();rsocial();
"""

SW_REGISTER_JS = r"""
if("serviceWorker" in navigator&&(location.protocol==="https:"||location.hostname==="localhost")){
  window.addEventListener("load",function(){try{navigator.serviceWorker.register("sw.js").catch(function(){})}catch(e){}});
}
"""

SERVICE_WORKER_JS = r"""
const CACHE = "workspace-coffee-clean-portrait-v23";
const CORE = ["./", "./index.html", "./manifest.webmanifest", "./icon-192.png", "./icon-512.png", "./icon-maskable-512.png", "./background.jpg"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  const sameOrigin = url.origin === location.origin;
  const isFont = url.hostname === "fonts.googleapis.com" || url.hostname === "fonts.gstatic.com" || url.hostname === "cdn.simpleicons.org";
  if (!sameOrigin && !isFont) return;

  // Live data and sign-in are never cached: always ask the server.
  if (sameOrigin && (url.pathname.startsWith("/api/") || url.pathname.startsWith("/auth/") || url.pathname === "/login")) return;

  // Pages: network first so updates show up, cache as the offline fallback.
  // Only a normal, successful page load is stored (never the login page or a redirect).
  if (req.mode === "navigate") {
    e.respondWith(
      fetch(req).then(res => {
        if (res.ok && !res.redirected && (url.pathname === "/" || url.pathname.endsWith("/index.html"))) {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put("./index.html", copy));
        }
        return res;
      }).catch(() => caches.match("./index.html"))
    );
    return;
  }

  // Everything else: cached copy first, refresh in the background
  e.respondWith(
    caches.match(req).then(hit => {
      const fresh = fetch(req).then(res => {
        if (res && (res.ok || res.type === "opaque")) {
          const copy = res.clone();
          caches.open(CACHE).then(c => c.put(req, copy));
        }
        return res;
      }).catch(() => hit);
      return hit || fresh;
    })
  );
});

"""

CATS: dict[str, str] = {
    "college": "College",
    "job": "Job",
    "freelance": "Freelance and design",
    "business": "My business",
}

DEFAULT_SEED_TASKS: list[tuple[str, str, str]] = [
    ("college", "Submit pending assignments", "high"),
    ("college", "Revise this week’s class notes and slides", "med"),
    ("college", "Make a study plan for the next exam", "high"),
    ("college", "Check fee, form and registration deadlines", "med"),
    ("job", "Reply to important emails and messages", "high"),
    ("job", "Plan this week’s top three priorities", "med"),
    ("job", "Update the daily or weekly work report", "med"),
    ("job", "Prepare for upcoming meetings", "low"),
    ("freelance", "Follow up with clients on pending work", "high"),
    ("freelance", "Send invoices for finished projects", "high"),
    ("freelance", "Back up all project files", "med"),
    ("freelance", "Add recent work to my portfolio", "low"),
    ("business", "Review sales, expenses and cash in hand", "high"),
    ("business", "Pay bills, taxes and supplier dues", "high"),
    ("business", "Follow up with customers and suppliers", "med"),
    ("business", "Plan this week’s marketing and social posts", "low"),
]


def uid() -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "".join(random.choices(alphabet, k=7))


def today_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def default_data() -> dict[str, Any]:
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    return {
        "tasks": [
            {"id": uid(), "c": c, "t": t, "p": p, "due": "", "done": False}
            for c, t, p in DEFAULT_SEED_TASKS
        ],
        "docs": [],
        "notes": [
            {
                "id": uid(),
                "t": "Welcome",
                "b": "Keep anything important here: contacts, deadlines, ideas, reminders. Pin a note to keep it at the top.",
                "g": "Important",
                "pin": True,
                "at": now_ms,
            }
        ],
        "social": {},
    }

# ---------------------------------------------------------------------------
# Storage: one JSON file per account, with a revision number per collection
# ---------------------------------------------------------------------------

SYNC_KEYS = ("tasks", "docs", "notes", "social", "gym", "plans", "usage", "gsuite")
MAX_BODY_BYTES = 40 * 1024 * 1024
MAX_ITEMS = 20000
_LOCK = threading.RLock()

# Only these files can be downloaded. Everything else in the folder
# (workspace_data.json, users/, *.py, .auth_secret ...) stays private.
STATIC_ALLOW = {
    "/",
    "/index.html",
    "/sw.js",
    "/manifest.webmanifest",
    "/icon-192.png",
    "/icon-512.png",
    "/icon-maskable-512.png",
    "/profile.jpg",
    "/background.jpg",
}


def _empty_for(key: str) -> Any:
    return {} if key in ("social", "gym", "plans", "usage", "gsuite") else []


def data_path_for(user_key: str) -> Path:
    if user_key == "guest":
        return DATA_FILE
    digest = hashlib.sha256(user_key.encode("utf-8")).hexdigest()[:40]
    return USERS_DIR / f"{digest}.json"


def load_data(path: Path = DATA_FILE, seed: bool = True) -> dict[str, Any]:
    with _LOCK:
        if not path.exists():
            if seed:
                data = default_data()
                data["_rev"] = {}
                save_data(data, path)
                return data
            return {k: _empty_for(k) for k in SYNC_KEYS} | {"_rev": {}}
        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("not an object")
        except (ValueError, OSError):
            # Never lose a damaged file: keep it aside and start clean.
            path.replace(path.with_name(path.name + f".corrupt-{int(time.time())}"))
            data = {}
        for k in SYNC_KEYS:
            data.setdefault(k, _empty_for(k))
        if not isinstance(data.get("_rev"), dict):
            data["_rev"] = {}
        return data


def save_data(data: dict[str, Any], path: Path = DATA_FILE) -> None:
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        tmp.replace(path)


def merge_by_id(
    existing: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
    resolver: Any = None,
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {x["id"]: x for x in existing if x.get("id")}
    for item in incoming or []:
        item_id = item.get("id")
        if not item_id:
            continue
        if item_id not in merged:
            merged[item_id] = item
        elif resolver is not None:
            merged[item_id] = resolver(merged[item_id], item)
        else:
            merged[item_id] = item
    return list(merged.values())


def valid_collection(key: str, value: Any) -> bool:
    if key in ("social", "gym", "plans", "usage", "gsuite"):
        return isinstance(value, dict) and len(value) <= 100
    return (
        isinstance(value, list)
        and len(value) <= MAX_ITEMS
        and all(isinstance(x, dict) for x in value)
    )


# Revisions are millisecond timestamps, so they never repeat after the server's
# data is reset. Anything below this is an old-style counter (1, 2, 3 ...).
_LEGACY_REV = 10**12


def next_rev(cur: int) -> int:
    return max(cur + 1, int(time.time() * 1000))


def merge_conflict(key: str, server_val: Any, client_val: Any) -> Any:
    """Two devices changed the same collection at once. Keep everything:
    the sending device's version of each item wins, items only the server has are kept."""
    if key == "usage":
        out = dict(server_val or {})
        for dev, ent in (client_val or {}).items():
            cur = out.get(dev)
            if not isinstance(cur, dict) or (isinstance(ent, dict) and ent.get("u", 0) >= cur.get("u", 0)):
                out[dev] = ent
        return out
    if key == "gsuite":
        s, c = dict(server_val or {}), dict(client_val or {})
        return {k: merge_by_id(list(s.get(k) or []), list(c.get(k) or [])) for k in ("docs", "sheets", "slides")}
    if key in ("social", "plans"):
        return {**(server_val or {}), **(client_val or {})}
    if key == "gym":
        s, c = dict(server_val or {}), dict(client_val or {})
        out = {**s, **c}
        for sub in ("log", "plan"):
            out[sub] = {**(s.get(sub) or {}), **(c.get(sub) or {})}
        for sub in ("photos", "lifts"):
            out[sub] = merge_by_id(list(s.get(sub) or []), list(c.get(sub) or []))
        s_nut, c_nut = s.get("nutLog") or {}, c.get("nutLog") or {}
        out["nutLog"] = {
            day: {**(s_nut.get(day) or {}), **(c_nut.get(day) or {})}
            for day in {**s_nut, **c_nut}
        }
        return out
    seen = {x.get("id") for x in client_val if x.get("id")}
    extra = [x for x in (server_val or []) if x.get("id") and x["id"] not in seen]
    return list(client_val) + extra


def sync_exchange(path: Path, body: dict[str, Any]) -> dict[str, Any]:
    """One round trip: store what this device changed, return what it is missing.

    body = {"have": {key: rev the device last saw},
            "changes": {key: {"base": rev the change was made on, "value": new value}}}
    """
    have = body.get("have") or {}
    changes = body.get("changes") or {}
    if not isinstance(have, dict) or not isinstance(changes, dict):
        raise ValueError("bad sync body")
    for key, ch in changes.items():
        if key not in SYNC_KEYS or not isinstance(ch, dict) or not valid_collection(key, ch.get("value")):
            raise ValueError(f"bad change for {key!r}")

    with _LOCK:
        data = load_data(path, seed=False)
        rev: dict[str, int] = data["_rev"]
        out: dict[str, Any] = {}
        dirty = False
        for key in SYNC_KEYS:
            cur = int(rev.get(key, 0))
            if key in changes:
                ch = changes[key]
                base = int(ch.get("base", 0) or 0)
                stored = bool(data.get(key))  # something is already saved for this collection
                if ch.get("seed"):
                    # Untouched starter data: only used if the server has nothing yet, so two devices
                    # opening the link at the same moment never duplicate the starter tasks.
                    if cur == 0 and not stored:
                        data[key] = ch["value"]
                        rev[key] = next_rev(cur)
                        dirty = True
                    else:
                        out[key] = data.get(key, _empty_for(key))
                    continue
                # An old-style number can match by accident after a reset, so merge instead.
                trusted = base == cur and (cur >= _LEGACY_REV or (cur == 0 and not stored))
                if trusted:
                    data[key] = ch["value"]
                else:
                    data[key] = merge_conflict(key, data.get(key), ch["value"])
                    out[key] = data[key]  # the device must adopt the merged result
                rev[key] = next_rev(cur)
                dirty = True
            elif int(have.get(key, 0) or 0) != cur:
                out[key] = data.get(key, _empty_for(key))
        if dirty:
            save_data(data, path)
        return {"rev": {k: int(rev.get(k, 0)) for k in SYNC_KEYS}, "data": out}


def commit_data(path: Path, mutate: Any) -> dict[str, Any]:
    """Apply `mutate(data)` and bump the revision of every collection that changed."""
    with _LOCK:
        data = load_data(path)
        before = {k: json.dumps(data.get(k), sort_keys=True) for k in SYNC_KEYS}
        mutate(data)
        for k in SYNC_KEYS:
            if json.dumps(data.get(k), sort_keys=True) != before[k]:
                data["_rev"][k] = next_rev(int(data["_rev"].get(k, 0)))
        save_data(data, path)
        return data


def public_state(data: dict[str, Any]) -> dict[str, Any]:
    return {k: data.get(k, _empty_for(k)) for k in SYNC_KEYS}


def build_backup_payload(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "v": 1,
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "tasks": data.get("tasks", []),
        "docs": data.get("docs", []),
        "notes": data.get("notes", []),
        "social": data.get("social", {}),
        "gym": data.get("gym", {}),
        "plans": data.get("plans", {}),
    }


def apply_backup_payload(data: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "tasks": merge_by_id(
            data.get("tasks", []),
            payload.get("tasks", []),
            lambda a, b: b if b.get("done") else a,
        ),
        "docs": merge_by_id(data.get("docs", []), payload.get("docs", [])),
        "notes": merge_by_id(
            data.get("notes", []),
            payload.get("notes", []),
            lambda a, b: b if (b.get("at") or 0) >= (a.get("at") or 0) else a,
        ),
        "social": {**data.get("social", {}), **(payload.get("social") or {})},
        "plans": {**data.get("plans", {}), **(payload.get("plans") or {})},
    }


def encode_sync_code(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def decode_sync_code(code: str) -> dict[str, Any]:
    raw = base64.b64decode(code.strip().encode("ascii"))
    return json.loads(raw.decode("utf-8"))


def resolve_social_web(platform: str, entry: dict[str, Any]) -> str:
    link = (entry.get("link") or "").strip()
    if link:
        if link.lower().startswith(("http://", "https://")):
            return link
        return "https://" + link.lstrip("/")
    handle = (entry.get("handle") or "").strip().lstrip("@")
    if not handle:
        return ""
    encoded = urllib.parse.quote(handle)
    templates = {
        "youtube": f"https://www.youtube.com/@{encoded}",
        "instagram": f"https://www.instagram.com/{encoded}",
        "facebook": f"https://www.facebook.com/{encoded}",
        "snapchat": f"https://www.snapchat.com/add/{encoded}",
        "tiktok": f"https://www.tiktok.com/@{encoded}",
    }
    return templates.get(platform, "")


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

class WorkspaceHandler(http.server.SimpleHTTPRequestHandler):
    server_version = "Workspace/2"

    # --- hooks the login portal overrides -------------------------------
    def current_user_key(self) -> str | None:
        """Account this request belongs to, or None if sign-in is needed."""
        return "guest"

    def current_user_info(self) -> dict[str, Any] | None:
        return None

    def auth_required(self) -> bool:
        return False

    # --- helpers ----------------------------------------------------------
    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._skip_cc = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location: str, set_cookie: str | None = None) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        if set_cookie:
            self.send_header("Set-Cookie", set_cookie)
        self.end_headers()

    def end_headers(self) -> None:
        if not getattr(self, "_skip_cc", False):
            # images and icons rarely change: let phones keep them for a week (the page itself is always revalidated)
            if (self.path or "").split("?")[0].lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                self.send_header("Cache-Control", "public, max-age=604800")
            else:
                self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    _gz_cache: dict = {}

    def _send_gzip_text(self) -> bool:
        """Send index.html / sw.js / manifest compressed (about 5x smaller on mobile data). Returns True if handled."""
        if "gzip" not in (self.headers.get("Accept-Encoding", "") or "").lower():
            return False
        clean = posixpath.normpath(urllib.parse.unquote(urllib.parse.urlparse(self.path).path))
        if clean not in ("/", "/index.html", "/sw.js", "/manifest.webmanifest"):
            return False
        fs_path = self.translate_path(self.path)
        try:
            st = os.stat(fs_path)
        except OSError:
            return False
        key = (fs_path, st.st_mtime_ns, st.st_size)
        data = self._gz_cache.get(key)
        if data is None:
            with open(fs_path, "rb") as fh:
                data = gzip.compress(fh.read(), 6)
            self._gz_cache.clear()
            self._gz_cache[key] = data
        ctype = self.guess_type(fs_path)
        self.send_response(200)
        self.send_header("Content-Type", ctype if "charset" in ctype or not ctype.startswith("text") else ctype)
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        return True

    def log_message(self, format: str, *args: Any) -> None:  # keep the 4-second sync polls out of the log
        if "/api/sync" in (self.path or ""):
            return
        super().log_message(format, *args)

    def translate_path(self, path: str) -> str:
        clean = posixpath.normpath(urllib.parse.unquote(urllib.parse.urlparse(path).path))
        base = self.directory if hasattr(self, "directory") else str(APP_DIR)
        if clean not in STATIC_ALLOW:
            return os.path.join(base, "__not_found__")
        return os.path.join(base, "index.html" if clean == "/" else clean.lstrip("/"))

    def _read_json(self) -> Any:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > MAX_BODY_BYTES:
            raise OverflowError("too large")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _require_user(self) -> str | None:
        key = self.current_user_key()
        if key is None:
            self._send_json(401, {"error": "Sign in required", "authRequired": True})
        return key

    # --- GET ----------------------------------------------------------------
    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path

        if path.startswith("/api/"):
            key = self._require_user()
            if key is None:
                return
            if path == "/api/me":
                self._send_json(200, {"uid": key, "user": self.current_user_info(), "authRequired": self.auth_required()})
                return
            if path == "/api/state":
                self._send_json(200, public_state(load_data(data_path_for(key))))
                return
            if path == "/api/backup":
                self._send_json(200, build_backup_payload(load_data(data_path_for(key))))
                return
            self._send_json(404, {"error": "Not found"})
            return

        if posixpath.normpath(path) in ("/", "/index.html") and self.current_user_key() is None:
            self._redirect("/login")
            return
        if self._send_gzip_text():
            return
        super().do_GET()

    # --- POST ---------------------------------------------------------------
    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "Not found"})
            return
        key = self._require_user()
        if key is None:
            return
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            self._send_json(415, {"error": "Send JSON"})
            return
        try:
            body = self._read_json()
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
        except OverflowError:
            self._send_json(413, {"error": "Too large"})
            return
        except Exception:
            self._send_json(400, {"error": "Invalid JSON"})
            return

        store = data_path_for(key)

        if path == "/api/sync":
            try:
                result = sync_exchange(store, body)
            except (ValueError, TypeError) as exc:
                self._send_json(400, {"error": str(exc)})
                return
            result["uid"] = key
            result["user"] = self.current_user_info()
            result["authRequired"] = self.auth_required()
            self._send_json(200, result)
            return

        if path == "/api/tasks":
            title = str(body.get("t", "")).strip()
            if not title:
                self._send_json(400, {"error": "Task title is required"})
                return
            task = {
                "id": uid(),
                "c": body.get("c", "college"),
                "t": title,
                "p": body.get("p", "med"),
                "due": body.get("due", ""),
                "done": False,
            }
            commit_data(store, lambda d: d["tasks"].insert(0, task))
            self._send_json(201, task)
            return

        if path == "/api/sync/import":
            data = commit_data(store, lambda d: d.update(apply_backup_payload(d, body)))
            self._send_json(200, public_state(data))
            return

        if path == "/api/sync/decode":
            try:
                decoded = decode_sync_code(str(body.get("code", "")))
                data = commit_data(store, lambda d: d.update(apply_backup_payload(d, decoded)))
            except Exception:
                self._send_json(400, {"error": "Invalid sync code"})
                return
            self._send_json(200, public_state(data))
            return

        self._send_json(404, {"error": "Not found"})


class ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def run_server(
    host: str | None = None,
    port: int | None = None,
    directory: Path = APP_DIR,
    handler_cls: type[WorkspaceHandler] = WorkspaceHandler,
) -> None:
    host = host or os.environ.get("WS_HOST") or ("0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    port = int(port or os.environ.get("PORT") or os.environ.get("WS_PORT") or 8000)
    handler = functools.partial(handler_cls, directory=str(directory))
    with ThreadingServer((host, port), handler) as httpd:
        print(f"Serving Workspace App at http://{host}:{port}")
        httpd.serve_forever()


if __name__ == "__main__":
    run_server()
