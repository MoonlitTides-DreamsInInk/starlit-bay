"""LDC 1.0 / Windows / per-user. The supervisor is the trusted local entrypoint."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time

SOURCE=Path(__file__).resolve().parent
PIN='8445318dab35b4ea1db2fa92604cb70ef9fee950ec51ec4f797d9c37a293fa7c'
DEFAULT=SOURCE/'managed-10'

def verify():
    if (os.name!='nt' or sys.maxsize<=2**32 or sys.version_info[:2]!=(3,11)
            or not sys.flags.isolated or not sys.dont_write_bytecode):
        raise SystemExit('请使用 Windows x64 和 python.exe -IBu -X utf8 manager10.py')
    raw=(SOURCE/'release10.json').read_bytes()
    if sha256(raw).hexdigest()!=PIN:raise SystemExit('发布清单校验失败，未连接实例。')
    files=json.loads(raw)
    for k,mark in files.items():
        p=SOURCE/k
        if (p.resolve()!=p or p.lstat().st_nlink!=1 or sha256(p.read_bytes()).hexdigest()!=mark):
            raise SystemExit('发布文件校验失败，请从已核对的原包重新解压。')
    import cryptography
    if cryptography.__version__!='50.0.2':
        raise SystemExit('请先核对 requirements.txt，未启动服务。')
    return files
