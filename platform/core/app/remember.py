"""Desktop convenience credentials. No administrator password or live bearer on disk."""
import os
from pathlib import Path
import re
import time
from native_core import OWNER_HELP, private_folder, require, win07
from keyring06 import dpapi
from storage import read, put, node, guard, blob, decode


class HomeBinding:
    """Only the managed local instance. No password, device key or login right."""
    context=blob(['ldc128/desktop/managed-instance'])

    def __init__(self,home):
        self.home=home
        self.path=home/'managed-instance-128.bin'

    def verify(self,status):
        if 'site' not in status and status.get('status')!='empty':return
        if not os.path.lexists(self.home):return
        node(self.home,True)
        win07.verify_private(self.home,True)
        if not os.path.lexists(self.path):
            # Before 1.28 only the managed instance could issue a desktop ticket.
            # A member window's device directory alone does not imply ownership.
            for folder in self.home.iterdir():
                if not re.fullmatch('[a-f0-9]{32}',folder.name):continue
                node(folder,True)
                if os.path.lexists(Ticket(self.home,folder.name).path):
                    require(status.get('site')==folder.name and status.get('owner_proof'),OWNER_HELP)
            return
        node(self.path)
        win07.verify_private(self.path)
        require(self.path.stat().st_size<=4096,OWNER_HELP)
        old=decode(dpapi(read(self.path),self.context,True))
        require(old['site']==status.get('site') and
                (not old['owner'] or old['owner']==status.get('owner_proof')) and
                (not old.get('claimed') or status.get('owner_proof') or status.get('claimed')),OWNER_HELP)
        return old

    def bind(self,status):
        old=self.verify(status)
        data=dict(site=status['site'],owner=status['owner_proof'],
                  claimed=bool(status['owner_proof'] or status.get('claimed')))
        if old==data:return
        private_folder(self.home)
        put(self.path,dpapi(blob(data),self.context),replace=old is not None)
        require(self.verify(status)==data,OWNER_HELP)

    def claimed(self,site):
        # The signed offline proof is unavailable while the new service owns the store.
        # Remember the confirmed claim immediately, then pin its proof at the next start.
        self.bind(dict(site=site,owner_proof='',claimed=True))


class Ticket:
    def __init__(self,home,site):
        guard(re.fullmatch('[0-9a-f]{32}',site))
        self.site=site
        self.folder=home/site
        self.path=self.folder/'remember-120.bin'
        self.context=blob(['ldc120/desktop/user',site])

    def check_path(self):
        for f in (self.folder.parent,self.folder):
            node(f,True)
            win07.verify_private(f,True)
        if os.path.lexists(self.path):
            node(self.path)
            win07.verify_private(self.path)
            return True
        return False

    def check(self,data):
        guard(type(data) is dict and set(data)=={'site','fp','secret','until'} and
              data['site']==self.site and type(data['until']) is int and
              time.time()<data['until']<=time.time()+30*86400 and
              all(re.fullmatch('[0-9a-f]{64}',data[k]) for k in ('secret','fp')))
        return data

    def load(self):
        if not os.path.lexists(self.path):return None
        guard(self.check_path() and self.path.stat().st_size<=4096)
        return self.check(decode(dpapi(read(self.path),self.context,True)))

    def save(self,data):
        prior=self.check_path()
        put(self.path,dpapi(blob(self.check(data)),self.context),replace=prior)
        guard(self.load()==data)

    def forget(self):
        if os.path.lexists(self.path) and self.check_path():self.path.unlink()
