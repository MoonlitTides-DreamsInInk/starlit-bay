(function(){
'use strict';
const arcT = (source, values) => window.BayI18n.t('desk', source, values);
const arcHT = (source, values) => String(arcT(source, values) ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));

const groups=[
  [arcT("基本信息"),[['nickname',arcT("常用称呼"),24],['role',arcT("角色与职责"),64],['anniversary',arcT("生日或纪念日"),40],['introduction',arcT("自我介绍"),480]]],
  [arcT("性格与喜好"),[['personality',arcT("性格与相处风格"),320],['values',arcT("在意的事"),320],['hobbies',arcT("爱好与兴趣"),320],['favorites',arcT("喜欢的事物"),320],['dislikes',arcT("不喜欢的事物"),320]]],
  [arcT("沟通与日常"),[['communication',arcT("沟通方式"),320],['boundaries',arcT("相处边界"),480],['habits',arcT("日常习惯"),320],['strengths',arcT("擅长的事"),320],['goals',arcT("近期目标"),480],['notes',arcT("其他补充"),1000]]]
];
const avatars={lake:arcT("湖畔"),moon:arcT("弯月"),pines:arcT("松林"),cabin:arcT("灯火"),sky:arcT("暮云"),dusk:arcT("帆影")};
const {candidate}=DeskUI;
const defaults={ink:'lake',yue:'moon',xi:'sky',star:'pines'};
const arrows='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7" aria-hidden="true"><path d="m8 9 4-4 4 4m0 6-4 4-4-4"/></svg>';
let session=null;
const avatar=(name,extra='')=>`<span class="pf-avatar pf-a-${Object.hasOwn(avatars,name)?name:'lake'} ${extra}" aria-hidden="true"></span>`;
const valid=s=>session===s&&s.env.root.isConnected;
function side(s){
 if(!valid(s))return;
 const {root,alias,labels,esc,icon}=s.env;
 const fields=s.card?.fields;
 const name=fields?.nickname||labels[alias];
 const title=`${name} ${arcHT("· 身份信息表")}`;
 const quit=candidate?arcT("退出并停服"):arcT("退出体验");
 root.innerHTML=`<button type="button" class="pf-open" data-profile-action="view" title="${esc(title)}" aria-label="${esc(title)}">
 ${avatar(fields?.avatar||defaults[alias])}
 <span class="pf-brief"><b>${esc(name)}</b><small>${arcHT("私人空间")}</small></span></button>
 ${candidate?'':`<button type="button" class="bare pf-change" data-profile-action="switch" aria-label="${arcHT("切换私人空间")}" title="${arcHT("切换私人空间")}">${arrows}</button>`}
 <button type="button" class="bare" title="${quit}" aria-label="${quit}" data-act="exit">${icon('exit')}</button>`;
}
function button(op,text,cls='border'){
 return `<button type="button" class="${cls}" data-profile-action="${op}">${text}</button>`;
}
function show(s,mode,content,footer=''){
 if(!valid(s))return;
 const d=s.dialog;
 s.mode=mode;
 const title=mode==='switch'?arcT("切换私人空间"):mode==='edit'?arcT("编辑身份信息"):arcT("身份信息表");
 d.dataset.mode=mode;
 d.innerHTML=`<div class="spread dialoghead"><h2 id="pf-heading">${title}</h2><button type="button" aria-label="${arcHT("关闭")}" class="bare" data-profile-action="close">${s.env.icon('close')}</button></div>
 <div class="pf-content">${content}<div class="pf-alert" role="alert" hidden></div></div>${footer?`<div class="bottom">${footer}</div>`:''}`;
 if(!d.open)d.showModal();
 d.scrollTop=0;
 const focus=d.querySelector(mode==='edit'?'[name=nickname]':'[data-profile-action=close]');
 focus?.focus({preventScroll:true});
}
function choose(s){
 const {alias,labels,esc,icon}=s.env;
 const rows=Object.entries(labels).filter(([key])=>!key.startsWith('hx')).map(([key,name])=>{
  const current=key===alias;
  return `<button type="button" class="pf-member" data-profile-action="choose" data-alias="${esc(key)}" ${current?'disabled aria-current="true"':''}>
  ${avatar(current?s.card?.fields.avatar||defaults[key]:defaults[key])}
  <span class="pf-brief"><b>${esc(name)}</b><small>${current?arcT("当前空间"):arcT("打开私人空间")}</small></span>
  ${icon(current?'check':'right')}</button>`;
 }).join('');
 show(s,'switch',`<p class="muted">${arcHT("仅可切换预置体验身份。独立账号由各自的客户端登录。")}</p><div class="pf-members">${rows}</div>`,button('view',arcT("我的身份信息"),'quiet'));
}
function view(s){
 const {esc}=s.env, {fields:f,writable,label}=s.card;
 const sections=groups.map(([title,rows])=>`<section><h3>${title}</h3><dl>${rows.map(([k,n])=>`<dt>${n}</dt><dd>${f[k]?esc(f[k]):`<span class="pf-none">${arcHT("未填写")}</span>`}</dd>`).join('')}</dl></section>`).join('');
 const intro=`<div class="pf-lead">${avatar(f.avatar,'pf-lg')}<div><strong>${esc(f.nickname)}</strong><small>${esc(label)} · ${candidate?arcT("管理员"):arcT("合成成员")} · ${writable?arcT("私人空间"):arcT("只读")}</small></div></div>`;
 show(s,'view',intro+sections,(candidate?'':button('switch',arcT("切换空间"),'quiet'))+(writable?button('edit',arcT("编辑资料"),'primary'):''));
}
function edit(s){
 const f=s.card.fields,{esc}=s.env;
 const fields=groups.map(([title,rows])=>`<section><h3>${title}</h3>${rows.map(([k,n,max])=>{
   const attrs=`name="${k}" maxlength="${max}" autocomplete="off"`;
   const input=max<100?`<input ${attrs} ${k==='nickname'?'required':''} value="${esc(f[k])}">`:`<textarea ${attrs} rows="2">${esc(f[k])}</textarea>`;
   return `<label class="field">${n}${input}</label>`;
 }).join('')}</section>`).join('');
 const picker=Object.entries(avatars).map(([k,n])=>`<label class="pf-preset" title="${esc(n)}"><input type="radio" name="avatar" value="${k}" aria-label="${esc(n)}" ${k===f.avatar?'checked':''}>${avatar(k)}<small>${n}</small></label>`).join('');
 show(s,'edit',`<form id="profile-fields" autocomplete="off"><p class="muted">${candidate?'':arcT("仅用于合成体验。")}${arcHT("修改称呼和头像不会改变成员身份或访问权限。")}</p><fieldset><legend>${arcHT("预设头像")}</legend><div class="pf-presets">${picker}</div></fieldset>${fields}</form>`,button('cancel',arcT("取消"),'quiet')+`<button class="primary" type="submit" form="profile-fields" data-profile-action="save">${arcHT("保存资料")}</button>`);
}
function failure(s,message,canReload=true){
 if(!valid(s))return;
 if(!s.dialog.open)return s.env.toast(message);
 const warn=s.dialog.querySelector('.pf-alert');
 if(warn){
  warn.hidden=false;
  warn.innerHTML=s.env.esc(message)+(canReload?button('reload',arcT("重新读取"),'link'):'');
  warn.scrollIntoView({block:'nearest'});
 }
}
async function load(s,display=false){
 if(!valid(s))return;
 const seq=++s.seq;
 try{
  const card=await s.env.api('profile_get',{});
  if(!valid(s)||s.seq!==seq)return;
  s.card=card;side(s);
  if(display&&s.dialog.open)view(s);
 }catch(e){
  if(valid(s)&&s.seq===seq){
    s.card=null;side(s);
    if(display){
      if(s.mode==='loading')s.dialog.querySelector('.pf-content .muted')?.remove();
      failure(s,e.message||arcT("暂时无法读取。"));
    }
  }
 }
}
function open(s){
 if(!valid(s))return;
 show(s,'loading',`<p class="muted">${arcHT("正在核对本人资料…")}</p>`);
 load(s,true);
}
async function save(s){
 if(!valid(s)||s.mode!=='edit'||s.saving)return;
 const form=s.dialog.querySelector('form');
 if(!form.reportValidity())return;
 const fields=Object.fromEntries(new FormData(form));
 if(!fields.nickname.trim()){
   form.elements.nickname.focus();failure(s,arcT("请填写常用称呼。"),false);return;
 }
 const revision=s.card.revision;
 s.saving=true;
 const seq=++s.seq;
 s.dialog.querySelectorAll('button,input,textarea').forEach(b=>b.disabled=true);
 try{
   const card=await s.env.api('profile_save',{fields,revision});
   if(!valid(s)||s.seq!==seq)return;
   s.card=card;side(s);view(s);s.bus?.postMessage('refresh');s.env.toast(arcT("身份信息已保存。"));
 }catch(e){
   if(s.seq===seq)failure(s,e.message||arcT("保存未确认，请先核对。"));
 }finally{
   s.saving=false;
   if(valid(s)&&s.mode==='edit')s.dialog.querySelectorAll('button,input,textarea').forEach(b=>b.disabled=false);
 }
}
async function route(s,ev){
 const b=ev.target.closest('[data-profile-action]');
 if(!b)return;
 ev.stopPropagation();
 if(b.dataset.profileAction==='save')return;
 ev.preventDefault();
 if(!valid(s)||s.saving||b.disabled)return;
 if(candidate&&['switch','choose'].includes(b.dataset.profileAction))return;
 const {alias,labels,switchTo}=s.env;
 switch(b.dataset.profileAction){
  case 'switch':choose(s);break;
  case 'choose':{
    const target=b.dataset.alias;
    if(!Object.hasOwn(labels,target)||target===alias)return;
    s.dialog.close();s.dialog.replaceChildren();s.seq++;
    try{await switchTo(target);}catch(e){if(valid(s))s.env.toast(e.message||arcT("无法切换身份。"));}
    break;
  }
  case 'view':case 'reload':open(s);break;
  case 'close':s.dialog.close();break;
  case 'edit':if(s.card?.writable)edit(s);break;
  case 'cancel':open(s);break;
 }
}
function clear(){
 if(!session)return;
 const s=session;session=null;
 s.bus?.close();s.env.root.removeEventListener('click',s.handle);
 s.env.root.replaceChildren();
 if(s.dialog.open)s.dialog.close();
 s.dialog.remove();s.card=null;
}
function render(env){
 if(!env?.root)return;
 if(session&&session.env.root===env.root&&session.env.alias===env.alias){
   const changed=session.env.canWrite!==env.canWrite;
   session.env=env;
   if(changed){
    const visible=session.dialog.open;
    if(visible)session.dialog.close();
    session.dialog.replaceChildren();
    session.card=null;
    side(session);
    if(visible&&!env.canWrite)env.toast(arcT("当前身份资料已转为只读，请重新查看。"));
    load(session);
   }
   return;
 }
 clear();
 const d=document.createElement('dialog');
 d.id='profileSheet';d.setAttribute('aria-labelledby','pf-heading');
 (env.root.closest('#shell')||document.body).append(d);
 const s=session={env,seq:0,card:null,dialog:d,mode:'',saving:false};
 DeskUI.dismissOutside(d,()=>valid(s)&&!s.saving&&s.mode!=='edit');
 s.handle=ev=>route(s,ev);
 env.root.addEventListener('click',s.handle);d.addEventListener('click',s.handle);
 d.addEventListener('submit',ev=>{ev.preventDefault();ev.stopPropagation();save(s);});
 d.addEventListener('cancel',ev=>{if(s.saving)ev.preventDefault();});
 d.addEventListener('close',()=>{if(!d.open){s.mode='';d.replaceChildren();}});
 if('BroadcastChannel' in window){
   s.bus=new BroadcastChannel('archive-profile-02-'+env.alias);
   s.bus.onmessage=()=>{
     if(!valid(s)||s.saving)return;
     if(s.mode==='edit')return failure(s,arcT("另一窗口已修改资料，重新读取会放弃当前编辑。"));
     load(s,s.mode==='view'||s.mode==='loading');
   };
 }
 side(s);load(s);
}
window.ProfileUI=Object.freeze({render,clear});
})();
