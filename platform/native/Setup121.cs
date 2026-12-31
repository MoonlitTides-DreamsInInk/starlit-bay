// SPDX-License-Identifier: MPL-2.0
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Globalization;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using System.Threading.Tasks;

namespace LdcDesktop {
    internal sealed class Setup121 : Form {
        internal readonly RadioButton Simple = new RadioButton(), Custom = new RadioButton(), Repair = new RadioButton();
        internal readonly TextBox[] Fields = new TextBox[4];
        internal readonly Button Apply = new Button(), Language = new Button();
        readonly Label[] labels = new Label[4];
        readonly Button[] browse = new Button[4];
        readonly Label status = new Label(), hint = new Label(), tip = new Label();
        readonly ToolTip paths = new ToolTip { InitialDelay=250, AutoPopDelay=12000 };
        readonly Label modeHint;
        readonly Panel canvas = new Panel();
        readonly PictureBox picture = new PictureBox();
        readonly Button cancel = new Button();
        readonly string[] zh = {"安装位置","程序","数据","工作区"};
        readonly string[] en = {"Location","Application","Data","Workspaces"};
        bool english, busy, done;
        string customApp="", updateApp="";
        internal string Result { get; private set; }
        string T(string cn,string us) { return english?us:cn; }

        internal Setup121() {
            english = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName!="zh";
            Font=new Font("Microsoft YaHei UI",9.5f);
            BackColor=Color.White; ForeColor=DeskStyle.Ink;
            StartPosition=FormStartPosition.CenterScreen;
            AutoScaleMode=AutoScaleMode.Dpi; AutoScaleDimensions=new SizeF(96,96);
            ClientSize=new Size(684,576);
            MinimumSize=new Size(560,436);
            AutoScroll=true; MaximizeBox=false;
            canvas.SetBounds(0,0,680,572); Controls.Add(canvas);
            picture.SetBounds(24,18,636,102);canvas.Controls.Add(picture);
            picture.SizeMode=PictureBoxSizeMode.StretchImage;
            Style(Language,540,136,120,false);
            Language.Click+=(s,e)=>{english=!english;Translate();};
            int i=0;
            foreach (var opt in new[]{Simple,Custom,Repair}) {
                opt.SetBounds(27+i*165,133,162,39);canvas.Controls.Add(opt);i++;
                opt.CheckedChanged+=(s,e)=>{if(((RadioButton)s).Checked)Mode();};
            }
            modeHint=Caption(26,181,631,38);modeHint.ForeColor=DeskStyle.Blue;modeHint.Visible=false;
            for(i=0;i<4;i++){
                int y=187+i*48;
                labels[i]=Caption(26,y,116,32);
                Fields[i]=new TextBox { BorderStyle=BorderStyle.None, ForeColor=DeskStyle.Ink };
                Fields[i].SetBounds(158,y+7,392,20);
                DeskStyle.Field(canvas,Fields[i],10,7);
                Fields[i].TextChanged+=ShowPath;
                var b = browse[i]=new Button();
                Style(b,573,y-1,87,false); int which=i;
                b.Click+=(s,e)=>Choose(which);
            }
            hint=Caption(26,381,628,42);hint.ForeColor=DeskStyle.Muted;
            tip=Caption(26,427,628,41);tip.ForeColor=DeskStyle.Muted;
            status=Caption(26,470,628,42);
            Style(cancel,370,519,116,false);cancel.Click+=(s,e)=>Close();
            Style(Apply,496,519,164,true);Apply.Click+=async(s,e)=>await Submit();
            CancelButton=cancel;
            Fields[0].TextChanged+=(s,e)=>{if(Simple.Checked)Fill();};
            Fields[0].Text=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Starlit Bay");
            Simple.Checked=true;
            Translate();
            FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};
            Shown+=(s,e)=>{
                foreach(var box in Fields)ShowPath(box,EventArgs.Empty);
                var area=Screen.FromControl(this).WorkingArea;
                if(Height>area.Height||Width>area.Width){
                    Size=new Size(Math.Min(Width+24,area.Width),Math.Min(Height,area.Height));
                    CenterToScreen();
                }
            };
        }
        Label Caption(int x,int y,int w,int h) {
            var t = new Label{AutoEllipsis=true,UseMnemonic=false,TextAlign=ContentAlignment.MiddleLeft};
            t.SetBounds(x,y,w,h);canvas.Controls.Add(t);return t;
        }
        void Style(Button b,int x,int y,int w,bool primary) {
            b.SetBounds(x,y,w,35);b.FlatStyle=FlatStyle.Flat;
            b.BackColor=primary?DeskStyle.Blue:Color.White;
            b.ForeColor=primary?Color.White:DeskStyle.Blue;
            b.FlatAppearance.BorderColor=primary?DeskStyle.Blue:DeskStyle.Line;
            b.Cursor=Cursors.Hand;canvas.Controls.Add(b);
        }
        void Translate(){
            Text=T("安装幻星湾","Install Starlit Bay")+" · 1.2.1";
            var image=DeskStyle.Banner(636,102,1);
            using(var g=Graphics.FromImage(image))
            using(var title=new Font(Font.FontFamily,15,FontStyle.Bold)){
                g.DrawString(T("幻星湾","Starlit Bay")+"   1.2.1",title,Brushes.White,78,20);
                g.DrawString(T("选择本机安装位置","Choose where to install"),Font,Brushes.White,80,59);
            }
            var old=picture.Image;picture.Image=image;if(old!=null)old.Dispose();
            Simple.Text=T("推荐安装","Recommended");
            Custom.Text=T("自定义位置","Custom locations");
            Repair.Text=T("更新或修复","Update or repair");
            Language.Text=english?"简体中文":"English"; cancel.Text=T("取消","Cancel");
            for(int i=0;i<4;i++){
                Fields[i].AccessibleName=labels[i].Text=english?en[i]:zh[i];
                browse[i].Text=T("浏览…","Browse…");
                browse[i].AccessibleName=browse[i].Text+" "+labels[i].Text;
            }
            Mode();
        }
        void ShowPath(object sender,EventArgs args){
            var box=(TextBox)sender;
            paths.SetToolTip(box,box.Text);
            if(!box.Focused){
                box.SelectionStart=box.TextLength;
                if(box.IsHandleCreated)box.ScrollToCaret();
            }
        }
        void Fill(){
            var root=Fields[0].Text.Trim().TrimEnd('\\');
            for(int i=1;i<4;i++)Fields[i].Text=root+"\\"+en[i];
        }
        bool wasRepair;
        void Mode(){
            if(wasRepair!=Repair.Checked) {
                if(Repair.Checked){customApp=Fields[1].Text;Fields[1].Text=updateApp;}
                else{updateApp=Fields[1].Text;Fields[1].Text=customApp;}
                wasRepair=Repair.Checked;
            }
            if(Simple.Checked)Fill();
            for(int i=0;i<4;i++){
                bool shown=i==1||(i==0?Simple.Checked:!Repair.Checked);
                labels[i].Visible=Fields[i].Visible=browse[i].Visible=shown;
                if(shown)ShowPath(Fields[i],EventArgs.Empty);
                Fields[i].ReadOnly=i!=0&&Simple.Checked;
                Fields[i].BackColor=Fields[i].ReadOnly?DeskStyle.Wash:Color.White;
                browse[i].Enabled=!Fields[i].ReadOnly;
            }
            modeHint.Visible=!Simple.Checked;
            modeHint.Text=Repair.Checked?T("请选择已安装的程序目录。数据与工作区将沿用原位置。","Select the installed application folder. Data and workspaces keep their locations."):
                T("可跨盘选择三个新目录，不能互相嵌套。浏览时请选择上级目录。","Choose three separate new folders. Browse selects a parent folder for each.");
            canvas.Invalidate();
            Apply.Text=Repair.Checked?T("确认更新","Update"):T("确认安装","Install");
            hint.Text=Repair.Checked?T("选择原公开版程序目录。先核验独立备份，再正常停服退出。保留原数据、工作区和模块启停选择。",
                "Select the existing public app folder. Verify a backup and stop the service first. Your data, workspaces and module choices are kept."):
                T("首次进入书桌时默认启用档案室、记忆库、交流和协作。各助手在工作区下独立使用自己的文件夹。",
                "Archive, Memory, Messaging and Collaboration are included. Each assistant gets a separate folder under Workspaces.");
            tip.Text=Repair.Checked?T("仅支持同一公开系列。请勿选择其他发行版。","Updates require a compatible public installation."):
                T("三个子目录须为新目录。实际库位于数据目录下的「单机数据」。首次登录后请另选磁盘备份。",
                "Choose new destination folders. Your library lives in Data\\单机数据. Set up backups separately on another drive.");
            status.Text="";
        }
        void Choose(int i) {
            using(var picker=new FolderBrowserDialog()){
                picker.Description=Repair.Checked?T("选择已有程序目录","Select the app folder"):
                    i==0?T("选择安装位置，确认后会创建下列三个目录","Select a location for the three folders"):
                    T("选择上级目录，将在其中新建 ","Choose a parent folder for ")+en[i];
                if(picker.ShowDialog(this)==DialogResult.OK)
                    Fields[i].Text=i==0||Repair.Checked?picker.SelectedPath:Path.Combine(picker.SelectedPath,en[i]);
            }
        }
        string Run(string input){
            var start=new ProcessStartInfo(Program.FileAt(@"core\app\runtime\python.exe"),"-IBu -X utf8 install13.py guided"){
                UseShellExecute=false,CreateNoWindow=true, WorkingDirectory=Program.Root,RedirectStandardInput=true,
                RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8
            };
            using(var child=Process.Start(start)){
                byte[] bytes=Encoding.UTF8.GetBytes(input+"\n");
                child.StandardInput.BaseStream.Write(bytes,0,bytes.Length);child.StandardInput.Close();
                string output=child.StandardOutput.ReadToEnd().Trim();child.WaitForExit();
                if(child.ExitCode==0&&output=="OK")return null;
                var lines=output.Split(new[]{'\r','\n'},StringSplitOptions.RemoveEmptyEntries);
                if(lines.Length<2)return T("请核对位置及程序包。","Check the locations and package.");
                return lines[lines.Length-(english?1:2)];
            }
        }
        async Task Submit(){
            if(busy)return;
            if(done){
                try {Process.Start(new ProcessStartInfo(Path.Combine(Result,"幻星湾.exe")){WorkingDirectory=Result});Close();}
                catch {status.Text=T("请从程序文件夹打开幻星湾。","Open the app from its installation folder.");}
                return;
            }
            var program=Fields[1].Text.Trim();
            var data=Fields[2].Text.Trim();var workspaces=Fields[3].Text.Trim();
            if(!Repair.Checked && Simple.Checked && String.IsNullOrWhiteSpace(Fields[0].Text)){
                status.Text=T("请确认安装位置。","Choose an installation location.");return;
            }
            object request=Repair.Checked?(object)new{action="update",program}:new{program,data,workspaces};
            var json=new JavaScriptSerializer().Serialize(request);
            busy=true;canvas.Enabled=false;
            status.ForeColor=DeskStyle.Blue;status.Text=T("正在核验程序与四个模块，请稍候…","Checking the application and four modules…");
            string error;
            try{error=await Task.Run(()=>Run(json));}
            catch{error=T("无法确认结果，请核对安装包与目录。","Could not verify the result. Check the package and target.");}
            busy=false;canvas.Enabled=true;
            if(error!=null){status.ForeColor=Color.Maroon;status.Text=error;return;}
            Result=program;done=true;
            foreach(Control c in canvas.Controls)if(c is Button||c is TextBox||c is RadioButton)c.Enabled=c==Apply||c==cancel;
            status.ForeColor=Color.SeaGreen;status.Text=T("已核验安装。可立即打开幻星湾，或稍后从程序目录启动。","Verified. Open now or start later from the application folder.");
            cancel.Text=T("完成","Finish"); Apply.Text=T("打开幻星湾","Open Starlit Bay"); Apply.Focus();
        }
        protected override void Dispose(bool disposing){
            if(disposing){paths.Dispose();if(picture.Image!=null)picture.Image.Dispose();}
            base.Dispose(disposing);
        }
    }
}
