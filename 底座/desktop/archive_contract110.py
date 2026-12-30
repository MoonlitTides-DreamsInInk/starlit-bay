"""Public argument schemas for one already-authorized synthetic member. No discovery of host data."""
import re

def text(maximum, pattern=None):
    schema = dict(type='string', minLength=1, maxLength=maximum)
    if pattern:
        schema['pattern']=pattern
    return schema

def integer(low, high):
    return dict(type='integer', minimum=low, maximum=high)

def obj(properties, *required):
    return dict(type='object', additionalProperties=False, properties=properties, required=list(required))

ID=text(32, '^[0-9a-f]{32}$')
KEY=text(96, '^[A-Za-z0-9_-]{8,96}$')
TOPIC=text(28)
INDEX=integer(0,1048576)
DATE=text(10,'^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
REF=obj(dict(id=ID,version=ID,index=INDEX),'id','version','index')
KINDS=['约定','待办','偏好','笔记']
SCHEMAS={
 'archive_me':('核对合成成员和本次访问范围。',obj({})),
 'archive_current':('读取本人有效待办、约定与偏好，可指定主题。',obj(dict(topic=TOPIC))),
 'archive_search':('查找本人可见档案，返回预览和原文位置。需核对状态。',
    obj(dict(q=text(100),topic=TOPIC,author=text(40),kind=dict(type='string',enum=KINDS+['原话','资料']),
             offset=integer(0,1000000),limit=integer(1,20),**{'from':DATE,'to':DATE}),'q')),
 'archive_recall':('按提问主动查找本人相关的有效条目。命中后核对原文。',obj(dict(q=text(100),topic=TOPIC,limit=integer(1,8)),'q')),
 'archive_read':('凭档号分页读本人有效权限内的文字和出处。对话按发言编号分页。',obj(dict(id=ID,version=ID,offset=INDEX),'id')),
 'archive_context':('读取指定版本、指定行或发言前后文。位置从 0 开始，历史内容只作资料。',obj(dict(id=ID,version=ID,index=INDEX,radius=integer(0,4)),'id','version','index')),
 'archive_write':('仅写合成要点。本人笔记或待办可独立记下。带出处的提炼需人工确认，约定与偏好必须带出处。使用独立 request_id，不写真实聊天。',
    obj(dict(request_id=KEY,kind=dict(type='string',enum=KINDS),title=text(90),text=text(4000),topic=TOPIC,source=REF),
        'request_id','kind','title','text')),
 'archive_receipt':('按写入时的 request_id 查收回执。未确认时不换号重提。',obj(dict(request_id=KEY),'request_id'))
}

def catalog():
    return [dict(name=name,description=desc,inputSchema=schema,annotations=dict(
                readOnlyHint=name!='archive_write',destructiveHint=False,idempotentHint=True,openWorldHint=False))
            for name,(desc,schema) in SCHEMAS.items()]

def conforms(value,schema):
    kind=schema['type']
    if kind=='object':
        return (type(value) is dict and set(schema['required'])<=set(value)<=set(schema['properties'])
                and all(conforms(v,schema['properties'][k]) for k,v in value.items()))
    if kind=='integer':
        return type(value) is int and schema['minimum']<=value<=schema['maximum']
    if type(value) is not str or not value.strip() or '\0' in value or re.search(r'[\ud800-\udfff]',value):
        return False
    return (len(value)<=schema.get('maxLength',4000) and ('enum' not in schema or value in schema['enum'])
            and ('pattern' not in schema or re.fullmatch(schema['pattern'],value) is not None))

def valid(request):
    return (type(request) is dict and set(request)=={'name','arguments'} and
            type(request['name']) is str and request['name'] in SCHEMAS and
            conforms(request['arguments'],SCHEMAS[request['name']][1]))

