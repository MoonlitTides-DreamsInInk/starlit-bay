"""Interactive smoke test for the synthetic desktop only. Requires Windows and WebView2."""
# SPDX-License-Identifier: MPL-2.0
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_smoke import stage


def instrument(app):
    native=Path(__file__).resolve().parents[1]/'platform/native'
    compiler=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    options=['/nologo','/codepage:65001','/langversion:5','/target:winexe','/platform:x64',
             '/define:DESK_CHECK','/optimize+','/win32manifest:'+str(native/'app.manifest'),
             '/out:TestView.exe','/r:System.dll','/r:System.Core.dll','/r:System.Drawing.dll',
             '/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll',
             '/r:lib/Microsoft.Web.WebView2.Core.dll','/r:lib/Microsoft.Web.WebView2.WinForms.dll']
    if (app/'web/lake.png').is_file():
        options.append('/resource:web/lake.png,BayLake')
    subprocess.run([compiler,*options,*sorted(native.glob('*.cs')),Path(__file__).with_name('Start130.cs')],
                   cwd=app,timeout=60,check=True,stdin=subprocess.DEVNULL)
    shutil.copyfile(app/'幻星湾.exe.config',app/'TestView.exe.config')


def session(app,work,step):
    import native_smoke as native
    from unittest.mock import patch
    result=[]
    if step=='reopen':
        (app/'restart.test').touch(exist_ok=False)
    try:
        with patch.object(native,'EXE','TestView.exe'), native.launch(native.Windows(),app,work) as ui:
            if ui.api.wait(ui.proc.handle,500000) != 0:
                raise TimeoutError('UI test did not complete')
    finally:
        log=app/'result.txt'
        if log.exists():
            result=log.read_text(encoding='utf-8-sig').splitlines()
            for line in result:
                if line.startswith(('PASS ', 'TIMEOUT ', 'FAIL ')):
                    print(line,flush=True)
            log.unlink()
        time.sleep(2)
    if 'PASS '+step not in result or any(line.startswith(('FAIL ', 'TIMEOUT ')) for line in result):
        raise RuntimeError('UI test did not verify '+step)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dist',required=True,type=Path)
    ap.add_argument('--shots',type=Path,help='Save synthetic UI screenshots in a new directory')
    ap.add_argument('--invitations',nargs='?',const='zh',choices=('zh','en'),help='Only check the invitation UI in a blank demo')
    opts=ap.parse_args()
    if os.name!='nt':
        ap.error('Requires an interactive Windows session and WebView2')
    source=Path(os.path.abspath(opts.dist))
    temp=Path(os.environ['TEMP']).absolute()
    if temp.resolve(strict=True)!=temp or temp.is_relative_to(source):
        ap.error('TEMP must be a real directory outside the package')
    if opts.shots:
        output=Path(os.path.abspath(opts.shots))
        if output.resolve()!=output or output.is_relative_to(source) or os.path.lexists(output):
            ap.error('Choose a fresh output directory outside the package')
    with tempfile.TemporaryDirectory(prefix='start140-',dir=temp) as tmp:
        work=Path(tmp)
        app=work/'demo'
        stage(source,app)
        instrument(app)
        try:
            if opts.invitations:
                (app/'invites.test').write_bytes(opts.invitations.encode('ascii'))
                session(app,work,'invite')
                if (app/'单机数据').exists():
                    raise RuntimeError('Unexpected installation')
                return
            quick=work/'quick'
            stage(source,quick)
            instrument(quick)
            (quick/'oneclick.test').touch(exist_ok=False)
            try:
                session(quick,work,'demo')
                if (quick/'单机数据').exists():
                    raise RuntimeError('Unexpected installation')
            finally:
                for image in quick.glob('screen-*.png'):
                    if image.resolve()==image:
                        shutil.copyfile(image,app/image.name)
            for step in ['setup','reopen']:
                session(app,work,step)
                if (app/'单机数据').exists():
                    raise RuntimeError('Unexpected installation')
        finally:
            if opts.shots:
                output.mkdir()
                for image in app.glob('screen-*.png'):
                    if image.resolve()==image and image.read_bytes().startswith(b'\x89PNG'):
                        shutil.copyfile(image,output/image.name)
            time.sleep(1)
    print('PASS disposable profiles and synthetic records removed')


if __name__=='__main__':
    main()
