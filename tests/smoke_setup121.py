"""Exercise the shipped setup form in a private desktop. Never open the daily desktop."""
# SPDX-License-Identifier: MPL-2.0
import argparse
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_smoke as native

PROBE=r'''
using System;
using System.Drawing;
using System.IO;
using System.Windows.Forms;
using System.Threading.Tasks;
namespace LdcDesktop {
    static class FormCheck {
        static void Check(bool value){if(!value)throw new Exception("verification");}
        static void Save(Form form,string file) {
            using(var image=new Bitmap(form.ClientSize.Width,form.ClientSize.Height)){
                form.Controls[0].DrawToBitmap(image,form.Controls[0].Bounds);
                image.Save(Program.FileAt(file+".png"),System.Drawing.Imaging.ImageFormat.Png);
            }
        }
        [STAThread] public static void Main() {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using(var ui=new Setup121()){
                ui.Shown+=async(s,e)=>{
                    try {
                        await Task.Delay(300);
                        Check(ui.Simple.Checked && ui.Fields[1].ReadOnly);
                        ui.Fields[0].Text=Path.Combine(Directory.GetParent(Program.Root.TrimEnd('\\')).FullName,"synthetic");
                        Check(ui.Fields[2].Text==Path.Combine(ui.Fields[0].Text,"Data"));
                        if(ui.Language.Text=="简体中文")ui.Language.PerformClick();
                        Save(ui,"setup-zh");
                        ui.Language.PerformClick();
                        ui.Custom.Checked=true;
                        Check(!ui.Fields[3].ReadOnly && !ui.Fields[0].Visible);
                        ui.Fields[3].Text=ui.Fields[0].Text+"-client";
                        Save(ui,"setup-en");
                        ui.Repair.Checked=true;
                        Check(!ui.Fields[3].Visible && !ui.Fields[2].Visible);
                        ui.Custom.Checked=true;
                        ui.Apply.PerformClick();
                        for(int i=0;i<900 && ui.Result==null && !ui.Apply.Enabled;i++)await Task.Delay(125);
                        Check(ui.Result==ui.Fields[1].Text && Directory.Exists(ui.Fields[2].Text)
                           && File.Exists(Path.Combine(ui.Fields[3].Text,".ldc121-workspaces.json"))
                           && !Directory.Exists(Path.Combine(ui.Fields[2].Text,"单机数据")));
                        File.WriteAllText(Program.FileAt("setup-ok.txt"),"OK");
                    }catch(Exception ex){File.WriteAllText(Program.FileAt("setup-fail.txt"),ex.GetType().Name);Environment.ExitCode=1;}
                    ui.Close();
                };
                Application.Run(ui);
            }
        }
    }
}
'''


def run(source,work,out):
    app=work/'media'
    native.stage(source,app)
    cs=Path(__file__).resolve().parents[1]/'platform/native'
    compiler=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    probe=work/'test.cs'
    probe.write_bytes(PROBE.encode())
    opts=['/nologo','/langversion:5','/codepage:65001','/main:LdcDesktop.FormCheck',
          '/target:winexe','/platform:x64','/out:CheckSetup.exe','/win32manifest:'+str(cs/'app.manifest'),
          '/resource:web/lake.png,BayLake','/r:System.dll','/r:System.Core.dll','/r:System.Drawing.dll',
          '/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll','/r:lib/Microsoft.Web.WebView2.Core.dll',
          '/r:lib/Microsoft.Web.WebView2.WinForms.dll']
    subprocess.run([compiler,*opts,*sorted(cs.glob('*.cs')),probe],cwd=app,check=True,timeout=60)
    with patch.object(native,'EXE','CheckSetup.exe'),native.launch(native.Windows(),app,work) as ui:
        if ui.api.wait(ui.proc.handle,180000)!=0:
            raise TimeoutError('Setup did not exit')
    if (app/'setup-ok.txt').read_text()!='OK':
        raise RuntimeError('Setup checks failed')
    if out:
        out.mkdir(exist_ok=False)
        for name in ('setup-en.png','setup-zh.png'):
            (out/name).write_bytes((app/name).read_bytes())
    print('PASS private Windows desktop: location preview, custom and update modes, languages and installation')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--dist',type=Path,required=True)
    ap.add_argument('--shots',type=Path)
    args=ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='form-',dir=os.environ['TEMP']) as folder:
        run(args.dist.resolve(),Path(folder).absolute(),args.shots)
