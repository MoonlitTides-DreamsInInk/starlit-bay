"""Small MCP tools server. Single JSON responses, no subscriptions or external calls."""
from dataclasses import dataclass
import base64
import binascii
import json
import secrets

from access import CATALOG
from center import Conflict, Denied, Uncertain

CURRENT = '2026-07-28'
LEGACY = ('2025-11-25', '2025-06-18', '2025-03-26')
VERSIONS = (CURRENT,)+LEGACY
PREFIX = 'io.modelcontextprotocol/'
VERSION, CLIENT, CAPS, INFO = (PREFIX+s for s in ('protocolVersion','clientInfo','clientCapabilities','serverInfo'))
SERVER = {'name':'ldc-core','version':'1.52.0'}
CAPABILITIES = {'tools':{'listChanged':False}}
HELP = '只开放 whoami 核对已配对的身份。'


@dataclass
class Session:
    device: str
    version: str
    ready: bool=False


def fail(code, message, request_id=None, *, status=400, data=None, modern=False):
    err=dict(code=code,message=message)
    if data is not None:err['data']=data
    msg=dict(jsonrpc='2.0',error=err)
    if request_id is not None or not modern:msg['id']=request_id
    return status,msg,{}


def tool_content(payload,bad=False):
    # Both strings and structured content describe exactly the same scoped value.
    return dict(content=[dict(type='text',text=json.dumps(payload,ensure_ascii=False,separators=(',',':')))],
                structuredContent=payload,isError=bad)


def valid_info(value):
    return type(value) is dict and all(type(value.get(k)) is str and 0<len(value[k])<=256 for k in ('name','version'))


def header_name(value):
    if value and value.startswith('=?base64?'):
        if not value.endswith('?='):return None
        try:return base64.b64decode(value[9:-2],validate=True).decode()
        except (ValueError,binascii.Error):return None
    return value


class Protocol:
    def __init__(self,access):
        self.access=access
        self.sessions={}

    def sweep(self):
        # An expired grant's display slot can have been reused since the last tick.
        active=self.access.sweep()
        self.sessions={k:s for k,s in self.sessions.items() if s.device in active}

    def terminate(self,g,sid):
        s=self.sessions.get(sid)
        if not s or g.id!=s.device:return 404
        del self.sessions[sid]
        return 204

    def dispatch(self,g,body,headers):
        if type(body) is not dict:
            return fail(-32600,'Invalid request')
        method=body.get('method')
        params=body.get('params',{})
        ident=body.get('id')
        notice='id' not in body
        if (body.get('jsonrpc')!='2.0' or type(method) is not str or not method
                or set(body)-{'id','method','jsonrpc','params'} or
                (not notice and type(ident) not in (str,int)) or
                (isinstance(ident,int) and abs(ident)>9007199254740991)):
            return fail(-32600,'Invalid request')
        if type(params) is not dict or type(params.get('_meta',{})) is not dict:
            return fail(-32602,'Invalid params',ident)
        meta=params.get('_meta',{})
        params={k:v for k,v in params.items() if k!='_meta'}
        sid=headers.get('mcp-session-id')
        hv=headers.get('mcp-protocol-version')
        modern=(VERSION in meta or hv==CURRENT or method=='server/discover' or
                (hv and hv not in LEGACY and not sid and method!='initialize'))
        extra={}
        session=None
        feature='tools/call' if method=='tools/call' else None

        def invalid():
            return fail(-32602,'Invalid params',ident,modern=modern)

        def mismatch():
            return fail(-32020,'MCP header mismatch',ident,modern=modern)

        def success(d):
            g.last=self.access.clock()
            if modern:
                d={**d,'resultType':'complete','_meta':{INFO:SERVER}}
            return 200,dict(jsonrpc='2.0',id=ident,result=d),extra

        if modern:
            if type(meta.get(VERSION)) is not str or type(meta.get(CAPS)) is not dict:
                return invalid()
            if CLIENT in meta and not valid_info(meta[CLIENT]):return invalid()
            if not hv or hv!=meta[VERSION] or headers.get('mcp-method')!=method:return mismatch()
            if sid is not None:return mismatch()
            if hv!=CURRENT:
                return fail(-32022,'Unsupported protocol version',ident,modern=True,
                            data=dict(requested=hv,supported=list(VERSIONS)))
        elif method=='initialize':
            if (notice or sid is not None or not valid_info(params.get('clientInfo')) or
                    type(params.get('capabilities')) is not dict or
                    type(params.get('protocolVersion')) is not str):
                return invalid()
            version=params['protocolVersion']
            if version not in LEGACY:version=LEGACY[0]
            if sum(s.device==g.id for s in self.sessions.values())>=16:
                return fail(-32603,'Too many open sessions',ident,status=429)
            sid=secrets.token_hex(32)
            self.sessions[sid]=Session(g.id,version)
            extra['Mcp-Session-Id']=sid
            return success(dict(protocolVersion=version,serverInfo=SERVER,capabilities=CAPABILITIES,instructions=HELP))
        else:
            if not sid:return fail(-32600,'Initialize first',ident)
            session=self.sessions.get(sid)
            if not session or session.device!=g.id:
                return fail(-32600,'Session unavailable',ident,status=404)
            if hv is not None and hv!=session.version:return mismatch()
            if session.version!='2025-03-26' and hv is None:return mismatch()
            if method=='notifications/initialized' and notice:
                session.ready=True
                g.last=self.access.clock()
                return 202,None,{}
            if not session.ready and method!='ping':
                return fail(-32600,'Session not ready',ident)

        if 'mcp-method' in headers and headers['mcp-method']!=method:return mismatch()
        if feature:
            if not isinstance(params.get('name'),str):return invalid()
            if (modern or 'mcp-name' in headers) and header_name(headers.get('mcp-name'))!=params['name']:
                return mismatch()
        elif 'mcp-name' in headers:return mismatch()

        if notice:
            # Never invoke a tool as a notification, including a write without an id.
            if not method.startswith('notifications/'):return 400,None,{}
            return 202,None,{}
        if method=='ping':
            if params:return invalid()
            return success({})
        if method=='server/discover' and modern:
            if params:return invalid()
            return success(dict(supportedVersions=list(VERSIONS),capabilities=CAPABILITIES,instructions=HELP))
        if method=='tools/list':
            if params:return invalid()
            return success(dict(tools=[CATALOG[k] for k in g.tools()]))
        if method!='tools/call':
            return fail(-32601,'Method not found',ident,status=404 if modern else 200)
        if set(params)-{'name','arguments'} or params['name'] not in g.tools():
            return invalid()
        name=params['name']
        args=params.get('arguments',{})
        if type(args) is not dict or set(args)!=set(CATALOG[name]['inputSchema']['properties']):
            return invalid()
        try:
            payload=self.access.call(g,name,args)
        except Conflict:
            return success(tool_content({'code':'stale','message':'状态已变，请重新读取当前任务。'},True))
        except Denied:
            return success(tool_content({'code':'unavailable','message':'当前连接无此操作或对象。'},True))
        except (Uncertain,OSError):
            return success(tool_content({'code':'unknown','message':'暂时无法核实，请按原操作号查询，勿重交。'},True))
        g.calls+=1
        return success(tool_content(payload))
