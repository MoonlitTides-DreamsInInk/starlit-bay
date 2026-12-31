"""One local rules client. No desktop ticket, database client, model or background service."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from member_stdio import Endpoint,Failed

def perform(client,request):
    op=request['op']
    if op=='step':
        from modules.crew08 import step
        return step(client.invoke,request['id'],request['numbers'])
    if op in ('remember','resume'):
        from modules.recall08 import remember,resume
        fn=remember if op=='remember' else resume
        return fn(client.invoke,request['id'],request['numbers'],request['project'],request['tasks'])
    raise ValueError()

def main():
    client=Endpoint()
    for line in sys.stdin.buffer:
        try:
            if len(line)>2048:raise ValueError()
            data=perform(client,json.loads(line))
            result=dict(ok=True,value=data)
        except Failed as err:result=dict(ok=False,status=err.status)
        except ValueError:result=dict(ok=False,status=409)
        except Exception:result=dict(ok=False,status=503)
        print(json.dumps(result,ensure_ascii=False,separators=(',',':')),flush=True)
if __name__=='__main__':main()
