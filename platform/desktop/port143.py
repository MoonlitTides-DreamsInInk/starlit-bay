# SPDX-License-Identifier: MPL-2.0
# Pure template for the local host. No shell, networking or implicit startup.
import json

def source(args):
    return r'''// Starlit Bay 1.2.1 · private native port. Importing does not connect.
// SPDX-License-Identifier: MPL-2.0
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {createInterface} from 'node:readline';
import {once} from 'node:events';

const invocation=__ARGS__;
const [account,host]=invocation.slice(-2);
const hash=text=>createHash('sha256').update(text,'utf8').digest('hex');
function ensure(test){if(!test)throw new Error('Unverified native receipt');}
const scope=['id','source','room','kind','sender','sender_name','sender_role','room_title','at','round'];
function roomKey(s){return s.startsWith('dm:')?'dm:'+s.slice(3).split(':').sort().join(':'):s;}
function validRoute(r){
  ensure(r.account===account && r.host===host && /^[a-f0-9]{32}$/.test(r.event));
}
function freeze(r){return Object.freeze({...r});}

// The host must implement open() and deliver() with its own approved, dedicated
// session API and return the literal text it read back. Never pass model output
// to a shell or use message text to select an account, command or session.
export async function listen({enabled=false,open,deliver,onState=()=>{},signal,onceOnly=false}={}){
  if(enabled!==true||signal?.aborted)return;
  ensure(typeof open==='function'&&typeof deliver==='function'&&typeof onState==='function');
  const child=spawn(invocation[0],invocation.slice(1),{stdio:['pipe','pipe','ignore'],windowsHide:true,shell:false});
  const ended=once(child,'close').catch(()=>[-1]);
  const input=createInterface({input:child.stdout,crlfDelay:Infinity});
  const ctrl=new AbortController();
  const stop=()=>{ctrl.abort();child.stdin.end();};
  signal?.addEventListener('abort',stop,{once:true});
  child.once('exit',()=>ctrl.abort());
  child.stdin.on('error',()=>ctrl.abort());
  const send=msg=>{
    ensure(!ctrl.signal.aborted && child.stdin.writable);
    child.stdin.write(JSON.stringify(msg)+'\n');
  };
  const dispatch=async (fn,...args)=>{
    const sig=ctrl.signal;
    ensure(!sig.aborted);
    let cancel;
    const interrupted=new Promise((_,reject)=>{
      cancel=()=>reject(new Error('Host interrupted'));
      sig.addEventListener('abort',cancel,{once:true});
    });
    try{return await Promise.race([fn(...args,sig),interrupted]);}
    finally{sig.removeEventListener('abort',cancel);}
  };
  let pending=null;
  try{
    send({op:'start',protocol:'bay.receive/1',account,host,mode:onceOnly?'once':'listen'});
    for await(const line of input){
      ensure(line.length<=196608);
      const item=JSON.parse(line);
      if(item.op==='result'){
        pending=null;
        await onState(freeze(item));
        continue;
      }
      const r=freeze(item.route);
      validRoute(r);
      if(item.op==='open'){
        ensure(!pending);
        const binding=await dispatch(open,r);
        const session=binding?.session;
        ensure(binding?.level==='native' && typeof session==='string' && /^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,159}$/.test(session));
        ensure(!r.session || r.session===session);
        pending={...r,session};
        send({op:'bound',id:r.event,session});
        continue;
      }
      ensure(item.op==='deliver' && pending);
      for(const k of ['identity','account','key','room','event','session','workspace','host'])ensure(pending[k]===r[k]);
      const e=freeze(item.event);
      ensure(e.id===r.event && roomKey(e.room)===r.room && e.sender!==account && typeof e.prompt==='string');
      const answer=await dispatch(deliver,r,e);
      ensure(answer?.verified===true && answer.id===e.id && answer.session===r.session && answer.prompt===e.prompt);
      const result={op:'outcome',id:e.id,session:r.session,promptHash:hash(answer.prompt),
        routeHash:hash(JSON.stringify(scope.map(k=>e[k]))),decision:answer.decision};
      if(answer.decision==='reply'){
        ensure(typeof answer.text==='string' && !!answer.text.trim() && Array.from(answer.text).length<=500);
        ensure(answer.handoff===undefined || typeof answer.handoff==='boolean');
        result.text=answer.text;
        result.handoff=answer.handoff===true;
      }else ensure(answer.decision==='silent' && !answer.text && !answer.handoff);
      pending=null;
      send(result);
    }
    const [code]=await ended;
    if(!signal?.aborted)ensure(code===0);
  }finally{
    signal?.removeEventListener('abort',stop);
    stop();input.close();
    const tick=setTimeout(()=>child.kill(),10000);
    try{await ended;}finally{clearTimeout(tick);}
  }
}
'''.replace('__ARGS__',json.dumps(args,ensure_ascii=True))
