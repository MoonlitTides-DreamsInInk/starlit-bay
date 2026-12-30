from dataclasses import dataclass
READ=('whoami',)
FIELDS={}

def tool(name, description, fields=()):
    properties = {k: dict(type='string', pattern='^[0-9a-f]{32}$', description=FIELDS[k]) for k in fields}
    return dict(name=name, description=description,
                inputSchema=dict(type='object', properties=properties, required=list(fields), additionalProperties=False),
                annotations=dict(readOnlyHint=name in READ, destructiveHint=False, openWorldHint=False,
                                 idempotentHint=True))
CATALOG={'whoami':tool('whoami','核对本设备及绑定成员，仅返回当前身份。')}
@dataclass
class Grant:
    id: str
    actor: str
    scopes: dict
    mode: str
    until: float
    status: str = 'valid'
    last: float | None = None
    calls: int = 0

    def tools(self):
        return READ
