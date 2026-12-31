"""Bounded client processes. The host schedules turns, clients perform all business calls."""
import json,subprocess,sys,threading
from .catalog import ROOT
from .members import local_env,TALK,WORK,ROOM
from .errors import DeliveryError,require

FLAGS=subprocess.CREATE_NO_WINDOW

def identity(env):
    cmd=[sys.executable,'-IBu','-X','utf8',str(ROOT/'member_stdio.py'),'--call']
    p=subprocess.run(cmd,cwd=ROOT,env=env,creationflags=FLAGS,capture_output=True,
                     input=b'{"name":"member_me","arguments":{}}\n',timeout=15)
    result=json.loads(p.stdout)
    require(p.returncode==0 and result.get('ok'),403,'身份核对未通过。')
    return result['value']

class Client:
    def __init__(self,server,alias,mode):
        self.server,self.alias=server,alias
        scopes={'check':(TALK,WORK,ROOM),'step':(TALK,WORK),
                'remember':(WORK,ROOM),'resume':(WORK,ROOM)}[mode]
        self.mode=mode
        env=server.members.issue(alias,scopes=scopes,write=mode in ('step','remember'),
                                 ttl=300 if mode=='step' else 90,
                                 writable_scopes=(ROOM,) if mode=='remember' else None)
        self.token=env['LDC_LAB_GRANT']
        self.env={**local_env(),**env}
        self.process=None

    def launch(self):
        if self.mode=='check':
            me=identity(self.env)
            require(me['synthetic'] is True and me['alias']==self.alias and
                    {'member_me','talk_list','work_board','archive_current'}<=set(me['tools']),403)
        else:
            cmd=[sys.executable,'-IBu','-X','utf8',str(ROOT/'modules/crew_actor.py')]
            self.process=subprocess.Popen(cmd,cwd=ROOT,env=self.env,creationflags=FLAGS,
                                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.env.clear()

    def send(self,job):
        request=dict(op=self.mode,id=job['id'],numbers=job['numbers'])
        if self.mode!='step':
            request.update(project=job['project'],tasks=job['tasks'])
        p=self.process
        def timeout():
            if p.poll() is None:p.kill()
        limit=threading.Timer(50,timeout)
        limit.daemon=True
        limit.start()
        try:
            p.stdin.write(json.dumps(request).encode('utf8')+b'\n')
            p.stdin.flush()
            line=p.stdout.readline(8193)
            require(0<len(line)<=8192 and line.endswith(b'\n'),503,'本地助手未返回完整结果。')
            response=json.loads(line)
            if response.get('ok') is not True:
                raise DeliveryError(response.get('status',503),'本轮未确认。')
            return response['value']
        finally:limit.cancel()

    def revoke(self):
        self.server.members.revoke(self.token)

    def close(self):
        self.revoke()
        self.env.clear()
        p=self.process
        if p is None:return
        try:
            try:p.stdin.close()
            except OSError:pass
            try:p.wait(3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(3)
        finally:p.stdout.close()
