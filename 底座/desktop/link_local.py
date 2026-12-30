"""Current-user DPAPI rendezvous for an explicitly remembered synthetic assistant."""
import hmac
import os
from pathlib import Path
import re
import secrets
import sys

from .catalog import ROOT
from .bay_roster import ASSISTANTS

# The isolated stdio entry points temporarily add ROOT only during import.
# Capture the verifier here, before they remove it from sys.path.
if (ROOT/'install13.py').is_file():
    from install13 import data_home, installed
else:  # The uninstalled bare desktop has no installation service.
    data_home=None

# The stdio side needs the existing file and Windows wrappers, never a core login.
sys.path.insert(0,str(ROOT/'core/app/service'))
try:
    from keyring06 import dpapi
    from storage import blob,decode,guard,node,put,read
finally:
    sys.path.pop(0)

DURATION=7*86400

def persistent(row):
    # A previous short or seven-day binding must never become an indefinite grant.
    rule=row['rule']
    return rule.get('auto14') is True and rule.get('persistent') is True and 'daily' in rule


def active(row,now):
    start=row['approved']
    return bool(start and now>=start and (persistent(row) or now-start<DURATION))


def proof(key,nonce):
    # One fresh, short-lived process claim. The DPAPI key never crosses HTTP.
    return hmac.digest(bytes.fromhex(key),b'link-10/'+nonce.encode('ascii'),'sha256').hex()

class Local:
    def __init__(self,home):
        path=Path(home)
        if data_home and installed(ROOT):
            guard(path==data_home(ROOT))
        else:
            guard(path==ROOT/'体验数据' or ROOT/'checks' in path.parents)
        guard(path.is_absolute() and path.resolve(strict=True)==path and not os.path.lexists(path/'.importing203'))
        self.home=path
        self.identity=node(path,True)

    def path(self,alias):
        guard(alias in ASSISTANTS and node(self.home,True)==self.identity)
        return self.home/('link10-'+alias+'.wrapped')

    def _context(self,alias,channel):
        return blob(['link-10',str(self.home),self.identity,alias,channel])

    def read(self,alias,channel=None):
        path=self.path(alias)
        if not os.path.lexists(path):return None
        raw=read(path)
        if channel and raw[:32]!=channel.encode('ascii'):return None
        public=raw[:32].decode('ascii')
        guard(re.fullmatch('[a-f0-9]{32}',public))
        row=decode(dpapi(raw[32:],self._context(alias,public),True))
        guard(row['alias']==alias and row['channel']==public and
              re.fullmatch('[a-f0-9]{64}',row['key']) and type(row['port']) is int)
        return row

    def route(self,channel):
        for alias in ASSISTANTS:
            row=self.read(alias,channel)
            if row:return row
        return None

    def valid(self,row):
        return self.read(row['alias'],row['channel'])==row

    def save(self,row,previous=None):
        alias,channel=row['alias'],row['channel']
        path=self.path(alias)
        if previous:guard(self.valid(previous))
        else:guard(not os.path.lexists(path))
        # The prefix only selects a public channel, never an authority.
        data=channel.encode('ascii')+dpapi(blob(row),self._context(alias,channel))
        put(path,data,replace=previous is not None)
        guard(self.valid(row))

    def move(self,row,port):
        fresh=dict(row,key=secrets.token_hex(32),port=port)
        self.save(fresh,row)
        return fresh

    def forget(self,row):
        path=self.path(row['alias'])
        if not os.path.lexists(path):return
        guard(self.valid(row))
        path.unlink()
