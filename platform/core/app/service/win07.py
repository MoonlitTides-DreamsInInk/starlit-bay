"""Small Windows boundary for a per-user LDC supervisor. No third-party packages."""
import os
from ctypes import (Structure, WinDLL, byref, sizeof, create_string_buffer, c_size_t,
                    c_void_p, c_longlong, c_wchar_p, cast, POINTER, get_last_error, WinError)
from ctypes.wintypes import BOOL, HANDLE, DWORD, WORD, BYTE

MB=1024**2
LIMIT_MB=1536
FLAGS=0x2000|0x100|0x08  # kill on job close, process memory, active process
kernel=WinDLL('kernel32',use_last_error=True)
security=WinDLL('advapi32',use_last_error=True)

def bind(dll,name,out,*args):
    fn=getattr(dll,name)
    fn.restype=out
    fn.argtypes=args
    return fn

def checked(ok):
    if not ok:raise WinError(get_last_error())
    return ok

close=bind(kernel,'CloseHandle',BOOL,HANDLE)
free=bind(kernel,'LocalFree',c_void_p,c_void_p)
self_process=bind(kernel,'GetCurrentProcess',HANDLE)
make_job=bind(kernel,'CreateJobObjectW',HANDLE,c_void_p,c_wchar_p)
set_job=bind(kernel,'SetInformationJobObject',BOOL,HANDLE,DWORD,c_void_p,DWORD)
get_job=bind(kernel,'QueryInformationJobObject',BOOL,HANDLE,DWORD,c_void_p,DWORD,c_void_p)
assign=bind(kernel,'AssignProcessToJobObject',BOOL,HANDLE,HANDLE)
member=bind(kernel,'IsProcessInJob',BOOL,HANDLE,HANDLE,POINTER(BOOL))
drive=bind(kernel,'GetDriveTypeW',DWORD,c_wchar_p)
volume=bind(kernel,'GetVolumeInformationW',BOOL,c_wchar_p,c_void_p,DWORD,c_void_p,c_void_p,POINTER(DWORD),c_void_p,DWORD)
opentoken=bind(security,'OpenProcessToken',BOOL,HANDLE,DWORD,POINTER(HANDLE))
gettoken=bind(security,'GetTokenInformation',BOOL,HANDLE,DWORD,c_void_p,DWORD,POINTER(DWORD))
sid_text=bind(security,'ConvertSidToStringSidW',BOOL,c_void_p,POINTER(c_wchar_p))
parse=bind(security,'ConvertStringSecurityDescriptorToSecurityDescriptorW',BOOL,c_wchar_p,DWORD,POINTER(c_void_p),c_void_p)
mkdir=bind(kernel,'CreateDirectoryW',BOOL,c_wchar_p,c_void_p)
get_acl=bind(security,'GetNamedSecurityInfoW',DWORD,c_wchar_p,DWORD,DWORD,c_void_p,c_void_p,POINTER(c_void_p),c_void_p,POINTER(c_void_p))
get_ace=bind(security,'GetAce',BOOL,c_void_p,DWORD,POINTER(c_void_p))
control=bind(security,'GetSecurityDescriptorControl',BOOL,c_void_p,POINTER(WORD),POINTER(DWORD))

class Basic(Structure):
    _fields_=[('time',c_longlong),('jobtime',c_longlong),('flags',DWORD),('minset',c_size_t),
              ('maxset',c_size_t),('active',DWORD),('mask',c_size_t),('priority',DWORD),('sched',DWORD)]

class Extended(Structure):
    _fields_=[('base',Basic),('io',c_longlong*6),('process',c_size_t),('job',c_size_t),
              ('process_peak',c_size_t),('job_peak',c_size_t)]

class Attributes(Structure):
    _fields_=[('length',DWORD),('descriptor',c_void_p),('inherit',BOOL)]

def in_job(process=None,job=None):
    found=BOOL()
    checked(member(process or self_process(),job,byref(found)))
    return bool(found.value)

class Job:
    def __init__(self):
        self.handle=checked(make_job(None,None))
        try:
            limits=Extended()
            limits.base.flags=FLAGS
            limits.base.active=1
            limits.process=LIMIT_MB*MB
            checked(set_job(self.handle,9,byref(limits),sizeof(limits)))
            self.verify()
        except BaseException:
            self.close()
            raise

    def verify(self):
        actual=Extended()
        checked(get_job(self.handle,9,byref(actual),sizeof(actual),None))
        if (actual.base.flags & FLAGS!=FLAGS or actual.base.active!=1 or actual.process!=LIMIT_MB*MB):
            raise OSError('job limits')
        return actual.process_peak//MB

    def attach(self,child):
        # Popen owns this process handle. A PID lookup could select a reused PID.
        handle=int(child._handle)
        checked(assign(self.handle,handle))
        if not in_job(handle,self.handle):raise OSError('job assignment')
        self.verify()

    def close(self):
        if self.handle:
            checked(close(self.handle))
            self.handle=None

def sid(ptr):
    value=c_wchar_p()
    checked(sid_text(ptr,byref(value)))
    try:return value.value
    finally:free(value)

def user():
    token=HANDLE()
    checked(opentoken(self_process(),8,byref(token)))
    try:
        n=DWORD()
        gettoken(token,1,None,0,byref(n))
        buf=create_string_buffer(n.value)
        checked(gettoken(token,1,buf,n,byref(n)))
        return sid(c_void_p.from_buffer(buf).value)
    finally:close(token)

def disk(parent):
    flags=DWORD()
    if drive(parent.anchor)!=3:raise OSError('local volume required')
    checked(volume(parent.anchor,None,0,None,None,byref(flags),None,0))
    if not flags.value & 8:raise OSError('persistent ACL required')

def private(path):
    disk(path)
    desc=c_void_p()
    checked(parse('D:P(A;OICI;FA;;;'+user()+')(A;OICI;FA;;;SY)',1,byref(desc),None))
    try:
        sa=Attributes(sizeof(Attributes),desc,False)
        checked(mkdir(str(path),byref(sa)))
    finally:free(desc)
    verify_private(path,True)

def verify_private(path,root=False):
    acl=c_void_p()
    desc=c_void_p()
    rc=get_acl(str(path),1,4,None,None,byref(acl),None,byref(desc))
    if rc:raise WinError(rc)
    try:
        flags,version=WORD(),DWORD()
        checked(control(desc,byref(flags),byref(version)))
        if root and not flags.value&0x1000:raise OSError('unprotected DACL')
        if not acl.value or WORD.from_address(acl.value+4).value!=2:raise OSError('unexpected DACL')
        principals=set()
        for i in range(2):
            ace=c_void_p()
            checked(get_ace(acl,i,byref(ace)))
            if BYTE.from_address(ace.value).value or DWORD.from_address(ace.value+4).value!=0x1f01ff:
                raise OSError('unexpected access')
            bits=BYTE.from_address(ace.value+1).value
            if bits & 12 or (path.is_dir() and bits&3!=3):raise OSError('unexpected inheritance')
            principals.add(sid(ace.value+8))
        if principals!={user(),'S-1-5-18'}:raise OSError('unexpected principals')
    finally:free(desc)

def environment():
    # No parent API keys, proxy settings, user PATH or Python startup customization.
    keys=('SystemRoot','WINDIR','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','SystemDrive')
    clean={k:os.environ[k] for k in keys if k in os.environ}
    clean['PATH']=os.path.join(os.environ['SystemRoot'],'System32')
    return clean
