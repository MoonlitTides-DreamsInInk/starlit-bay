using System;
using System.Drawing;
using System.Windows.Forms;

namespace LdcDesktop {
    internal sealed class HistoryPicker125 : Form {
        internal HistoryPicker125(Icon icon,LiveImport125.Target[] targets,Action<LiveImport125.Target> open){
            bool en=UiLanguage.English;
            bool empty=targets.Length==0;
            Icon=icon;Text=en?"Starlit Bay · Import chats":"幻星湾 · 导入对话";
            Font=new Font("Microsoft YaHei UI",10);ForeColor=DeskStyle.Ink;BackColor=Color.White;
            StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.FixedDialog;
            MinimizeBox=MaximizeBox=false;AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
            ClientSize=new Size(516,empty?226:370);
            var title=new Label{Left=24,Top=23,Width=468,Height=37,Font=new Font(Font.FontFamily,14,FontStyle.Bold),
                Text=empty?(en?"No compatible source":"暂未适配或未连接"):(en?"Choose an assistant and source":"选择助手和来源")};
            Controls.Add(title);
            var note=new Label{Left=24,Top=65,Width=468,Height=empty?92:44,ForeColor=DeskStyle.Muted,
                Text=empty?(en?"Check the device connection and archive permissions. See the handbook for compatible history adapters.":
                "请核对该成员的连接器是否已启用、个人档案权限是否有效。其他客户端可参照「插件开发指南 → 对话导入」接入。"):
                (en?"Each device has its own preview and follow controls.":"每个来源分别预检、确认和停止自动采集。")};
            Controls.Add(note);
            var chats=new ListBox{Left=24,Top=103,Width=468,Height=194,BorderStyle=BorderStyle.FixedSingle,
                ForeColor=DeskStyle.Ink,IntegralHeight=false,HorizontalScrollbar=true,AccessibleName=title.Text};
            var done=new Button{Left=368,Top=ClientSize.Height-58,Width=124,Height=35,BackColor=DeskStyle.Blue,ForeColor=Color.White,
                FlatStyle=FlatStyle.Flat,Text=empty?(en?"Close":"关闭"):(en?"Continue":"继续")};
            if(!empty){
                chats.DrawMode=DrawMode.OwnerDrawFixed;
                chats.ItemHeight=62;
                chats.DrawItem+=(s,e)=>{
                    if(e.Index<0)return;
                    var entry=(LiveImport125.Target)chats.Items[e.Index];
                    var rect=e.Bounds;
                    bool on=(e.State&DrawItemState.Selected)!=0;
                    using(var brush=new SolidBrush(on?Color.FromArgb(230,241,252):Color.White))
                        e.Graphics.FillRectangle(brush,rect);
                    var flags=TextFormatFlags.NoPrefix|TextFormatFlags.EndEllipsis|TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter;
                    var titleRect=new Rectangle(rect.Left+12,rect.Top+3,rect.Width-24,29);
                    var subtitle=new Rectangle(rect.Left+12,rect.Top+31,rect.Width-24,25);
                    string label=entry.member+"   "+entry.account.ToUpperInvariant()+"     ·     "+entry.provider;
                    if(entry.following)label+=en?"     • Following":"     • 跟随中";
                    using(var bold=new Font(chats.Font,FontStyle.Bold)){
                        TextRenderer.DrawText(e.Graphics,label,bold,titleRect,on?DeskStyle.Blue:DeskStyle.Ink,flags);
                    }
                    TextRenderer.DrawText(e.Graphics,entry.device,chats.Font,subtitle,DeskStyle.Muted,flags);
                    e.Graphics.DrawLine(Pens.AliceBlue,rect.Left+10,rect.Bottom-1,rect.Right-10,rect.Bottom-1);
                    if(on && chats.Focused)ControlPaint.DrawBorder(e.Graphics,rect,DeskStyle.Blue,ButtonBorderStyle.Solid);
                };
                foreach(var item in targets)chats.Items.Add(item);
                Controls.Add(chats);chats.SelectedIndex=0;
                chats.DoubleClick+=(s,e)=>done.PerformClick();
            }
            done.Click+=(s,e)=>{
                var source=chats.SelectedItem as LiveImport125.Target;
                Close();if(source!=null)open(source);
            };
            Controls.Add(done);AcceptButton=done;KeyPreview=true;
            KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Escape)Close();};
        }
    }
}
