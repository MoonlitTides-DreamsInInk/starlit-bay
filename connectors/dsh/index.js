// Opt-in DSH host plugin. No hooks on chats, model calls or implicit acknowledgments.
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
export const name='bay20-receiver';
export function connect(config){
  const {root,home,channel,identity,profile}=config;
  const account=typeof profile==='string'&&/^[a-z][a-z0-9_-]{2,39}$/.test(profile);
  const formal=config.formal===true;
  if(profile&&!account)throw Error('invalid profile');
  if(formal&&(!account||identity||channel))throw Error('formal binding');
  if(config.account&&(!account||!/^hx[0-9]{6}$/.test(config.account)))throw Error('account mismatch');
  if(!path.isAbsolute(root)||!path.isAbsolute(home)||(!account&&(!/^[0-9a-f]{32}$/.test(channel)||
     !['xi','ink','yue'].includes(identity))))throw Error('binding');
  if(config.nativeWake===true&&(!account||typeof config.account!=='string'||!/^hx[0-9]{6}$/.test(config.account)))throw Error('wake identity');
  if(config.workspaceMode&&!config.workspace)throw Error('missing workspace');
  if(config.workspace&&(!account||typeof config.workspace!=='string'||!path.isAbsolute(config.workspace)||
     config.nativeWake===true||config.statusOnly===true||!['observe','native'].includes(config.workspaceMode||'observe')))
    throw Error('workspace binding');
  const workspace=config.workspace?['--workspace',config.workspace,'--wake-host','dsh',
    '--workspace-mode',config.workspaceMode||'observe']:[];
  const mode=config.wakeMode||(formal?'observe':'native');
  if(!['observe','receipt','native'].includes(mode)||formal&&mode==='native')throw Error('mode');
  const wake=config.nativeWake===true?['--wake-account',config.account,'--wake-host','dsh','--wake-mode',mode]:[];
  if(config.statusOnly===true&&!wake.length)throw Error('missing receiver');
  const bind=[...(formal?['--formal']:[]),...(config.account?['--expect-account',config.account]:[]),
              ...(config.statusOnly===true?['--status-only']:[])];
  const file=fileURLToPath(new URL(account?'./bay18.py':'./bay17.py',import.meta.url));
  const child=spawn(path.join(root,'core','app','runtime','python.exe'),
    ['-IBu','-X','utf8',file,'--root',root,'--home',home,...(account?['--profile',profile]:['--identity',identity,'--channel',channel]),'--transport','lines',...bind,...wake,...workspace],
    {cwd:root,shell:false,windowsHide:true,stdio:['pipe','pipe','ignore']});
  let closed=false,seq=Promise.resolve(),waiting;
  const stop=()=>{
    if(closed)return;closed=true;
    waiting?.reject(Error('disconnected'));waiting=null;
    child.stdin.end();
    const reap=setTimeout(()=>{if(child.exitCode===null)child.kill()},wake.length||workspace.length?180000:3000);reap.unref();
  };
  child.once('error',stop);child.once('exit',stop);child.stdin.on('error',stop);
  const input=createInterface({input:child.stdout});
  input.on('line',line=>{
    const job=waiting;waiting=null;if(!job)return stop();
    try{const r=JSON.parse(line);if(!r.ok)throw Error('bay '+r.status);job.resolve(r.value);}
    catch(e){job.reject(e);}
  });
  function call(name,args={}){
    const task=seq.then(()=>new Promise((resolve,reject)=>{
      if(closed)return reject(Error('closed'));
      const body=JSON.stringify({name,arguments:args})+'\n';
      if(Buffer.byteLength(body)>65536)return reject(Error('size'));
      const timer=setTimeout(()=>{stop()},25000);timer.unref();
      waiting={resolve:v=>{clearTimeout(timer);resolve(v)},reject:e=>{clearTimeout(timer);reject(e)}};
      child.stdin.write(body);
    }));
    seq=task.catch(()=>{});return task;
  }
  return {call,stop};
}
export function apply(ctx,config={}){attach(ctx,config)}
// A harness embedding this module may supply an explicit local handler.
export function attach(ctx,config={},receive=null){
  if(config.enabled!==true)return;
  let client,timer,done=false,last=null,failures=0,requested=false,priorState;
  async function check(){
    if(done)return;
    let delay=6000;
    try{
      client??=connect(config);
      if(config.statusOnly===true){
        const s=await client.call('bay20_status');
        if(s.synthetic!==(config.formal!==true))throw Error('binding');
        const stamp=JSON.stringify(s);
        if(!done&&stamp!==last){last=stamp;ctx.emit('bay20/receiver',s);}
        if(['rejected','cancelled','expired','revoked'].includes(s.state)){client.stop();return;}
        failures=0;
      }else if(config.profile){
        let state=await client.call('account_status');
        if(state.state==='empty'&&config.application&&!requested){
          requested=true;
          state=await client.call('account_apply',config.application);
        }
        if(state.state!==priorState){
          priorState=state.state;
          ctx.emit('bay18/status',{state:state.state,account:state.account||''});
        }
        if(state.state==='active'){
          if(config.account&&config.account!==state.account)throw Error('identity');
          const me=await client.call('member_me');
          if(me.synthetic!==(config.formal!==true)||me.alias!==state.account)throw Error('binding');
          if(config.workspace){
            const status=await client.call('workspace_status');
            if(!done)ctx.emit('bay120/workspace',status);
          }
          const data=config.workspace&&!me.tools.includes('talk_summary')?null:await client.call('talk_summary');
          const stamp=data&&state.account+'-'+data.notify_count+'-'+data.latest;
          if(data&&stamp!==last&&!done){
            last=stamp;
            ctx.emit('bay18/unread',{identity:state.account,count:data.notify_count});
            if(receive)await receive(client.call,data.notify_count);
          }
        }else{
          last=null;
          if(['rejected','cancelled','expired','revoked'].includes(state.state)){client.stop();return;}
        }
        failures=0;
      }else{
      const state=await client.call('link_status');
      if(state.alias!==config.identity)throw Error('identity');
      if(state.state==='pending'){
        ctx.emit('bay17/pairing',{identity:config.identity});delay=2000;
      }else if(state.state==='online'){
        const data=await client.call('talk_summary');
        const stamp=data.notify_count+'-'+data.latest;
        if(stamp!==last&&!done){
          last=stamp;
          ctx.emit('bay17/unread',{identity:config.identity,count:data.notify_count});
          if(receive)await receive(client.call,data.notify_count);
        }
        failures=0;
      }
      }
    }catch{
      client?.stop();client=null;last=null;
      if(++failures>5&&!config.profile)return;
      delay=Math.min(60000,2000*2**failures);
    }
    if(!done){timer=setTimeout(check,delay);timer.unref();}
  }
  ctx.effect(()=>()=>{done=true;clearTimeout(timer);client?.stop()},'bay20 lifecycle');
  void check();
  // No conversation hook or public HTTP endpoint.
}
