// SPDX-License-Identifier: MPL-2.0
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.Linq;
using System.Windows.Forms;

namespace LdcDesktop {
    internal sealed class DatePicker125 : Form {
        readonly HashSet<DateTime> marks;
        readonly Button[] cells=new Button[42];
        readonly ComboBox years,months;
        readonly Button apply,range;
        readonly Label summary;
        DateTime cursor;
        DateTime? begin,end;
        bool pairing,painting;
        internal string[] Selection {get;private set;}
        static string T(string cn,string en){return UiLanguage.English?en:cn;}
        internal static string Key(DateTime d){return d.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture);}
        static DateTime Parse(string d){return DateTime.ParseExact(d,"yyyy-MM-dd",CultureInfo.InvariantCulture);}
        internal static string Caption(string[] dates){
            if(dates==null||dates.Length==0)return T("全部日期","All dates");
            return (dates[0]==dates[1]?dates[0]:dates[0]+" – "+dates[1]).Replace('-','/');
        }
        sealed class DayButton : Button {
            bool hover;
            protected override void OnMouseEnter(EventArgs e){base.OnMouseEnter(e);hover=true;Invalidate();}
            protected override void OnMouseLeave(EventArgs e){base.OnMouseLeave(e);hover=false;Invalidate();}
            protected override void OnPaint(PaintEventArgs e){
                base.OnPaint(e);
                if(SystemInformation.HighContrast)return;
                var g=e.Graphics;
                var r=new Rectangle(1,1,Width-3,Height-3);
                g.Clear(Color.White);
                bool day=Tag is DateTime;
                var fill=hover&&Enabled&&BackColor!=DeskStyle.Blue?Color.FromArgb(229,241,252):BackColor;
                var border=Focused&&ShowFocusCues?DeskStyle.Blue:FlatAppearance.BorderSize>0?DeskStyle.Line:Color.Transparent;
                DeskStyle.Round(g,r,7,fill,border);
                if(day)r.Height-=5;
                TextRenderer.DrawText(g,Text,Font,r,Enabled?ForeColor:DeskStyle.Muted,
                    TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPadding);
                if(day&&Marked){
                    g.SmoothingMode=SmoothingMode.AntiAlias;
                    using(var ink=new SolidBrush(ForeColor==Color.White?Color.White:Color.FromArgb(23,117,190)))
                        g.FillEllipse(ink,Width/2-2,Height-9,5,5);
                }
            }
            internal bool Marked;
        }
        Button Btn(string text,int x,int y,int width,Action action){
            var b=new DayButton{Text=text,Left=x,Top=y,Width=width,Height=34,Cursor=Cursors.Hand,
                TabStop=true,FlatStyle=FlatStyle.Flat,BackColor=DeskStyle.Wash,ForeColor=DeskStyle.Blue};
            b.FlatAppearance.BorderColor=DeskStyle.Line;
            b.Click+=(s,e)=>action();Controls.Add(b);return b;
        }
        Label Note(string text,int x,int y,int width){
            var l=new Label{Text=text,Left=x,Top=y,Width=width,Height=25,TextAlign=ContentAlignment.MiddleCenter,
                ForeColor=DeskStyle.Muted};Controls.Add(l);return l;
        }
        ComboBox SelectBox(int x,int width){
            var cb=new ComboBox{Left=x,Top=76,Width=width,DropDownStyle=ComboBoxStyle.DropDownList};
            Controls.Add(cb);cb.SelectedIndexChanged+=(s,e)=>{
                if(painting||years==null||months==null||years.SelectedIndex<0||months.SelectedIndex<0)return;
                cursor=new DateTime((int)years.SelectedItem,months.SelectedIndex+1,1);
                Render();
            };
            return cb;
        }
        internal DatePicker125(string title,IEnumerable<string> keys,string[] current){
            marks=new HashSet<DateTime>(keys.Select(Parse));
            if(current!=null&&current.Length==2){
                begin=Parse(current[0]);end=Parse(current[1]);pairing=begin!=end;
            }
            cursor=begin??(marks.Count>0?marks.Max():DateTime.Today);
            Text=title;BackColor=Color.White;ForeColor=DeskStyle.Ink;ShowInTaskbar=false;
            Font=new Font("Microsoft YaHei UI",10);ShowIcon=false;
            AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
            FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=MinimizeBox=false;
            StartPosition=FormStartPosition.CenterParent;ClientSize=new Size(386,474);
            string[] quick={T("今天","Today"),T("昨天","Yesterday"),T("近 7 天","Last 7 days"),T("近 30 天","Last 30 days")};
            for(int i=0;i<4;++i){
                int k=i;
                Btn(quick[k],16+i*90,18,85,()=>{
                    begin=DateTime.Today.AddDays(new[]{0,-1,-6,-29}[k]);
                    end=k==1?begin:DateTime.Today;pairing=k>1;cursor=begin.Value;Render();
                });
            }
            Btn("‹",16,71,39,()=>MoveBy(-1,true)).AccessibleName=T("上个月","Previous month");
            Btn("›",330,71,39,()=>MoveBy(1,true)).AccessibleName=T("下个月","Next month");
            years=SelectBox(84,91);months=SelectBox(185,116);
            years.AccessibleName=T("年","Year");months.AccessibleName=T("月","Month");
            for(int m=1;m<=12;m++)months.Items.Add(T(m+" 月",CultureInfo.InvariantCulture.DateTimeFormat.GetMonthName(m)));
            var week=T("一 二 三 四 五 六 日","Mo Tu We Th Fr Sa Su").Split(' ');
            for(int i=0;i<7;i++)Note(week[i],18+i*50,113,46);
            for(int i=0;i<42;i++){
                int n=i;
                var btn=Btn("",18+i%7*50,144+i/7*38,46,()=>Choose((DateTime)cells[n].Tag));
                btn.FlatAppearance.BorderSize=0;
                btn.PreviewKeyDown+=(s,e)=>{if(e.KeyCode>=Keys.Left&&e.KeyCode<=Keys.Down)e.IsInputKey=true;};
                btn.KeyDown+=(s,e)=>{
                    if(e.KeyCode==Keys.PageDown||e.KeyCode==Keys.PageUp){
                        e.SuppressKeyPress=true;MoveBy(e.KeyCode==Keys.PageUp?-1:1,true);return;
                    }
                    int step=e.KeyCode==Keys.Up?-7:e.KeyCode==Keys.Down?7:e.KeyCode==Keys.Left?-1:e.KeyCode==Keys.Right?1:0;
                    if(step!=0){e.SuppressKeyPress=true;cursor=(DateTime)btn.Tag;MoveBy(step,false);}
                };
                cells[i]=btn;
            }
            summary=Note("",12,379,362);
            range=Btn(T("自选区间","Date range"),16,419,112,()=>{pairing=!pairing;begin=end=null;Render();});
            Btn(T("全部日期","All dates"),158,419,112,()=>{Selection=new string[0];DialogResult=DialogResult.OK;});
            apply=Btn(T("应用","Apply"),280,419,89,()=>{
                if(!begin.HasValue||!end.HasValue)return;
                Selection=new[]{Key(begin.Value),Key(end.Value)};DialogResult=DialogResult.OK;
            });
            AcceptButton=apply;KeyPreview=true;
            KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Escape&&!years.DroppedDown&&!months.DroppedDown){
                e.SuppressKeyPress=true;DialogResult=DialogResult.Cancel;}};
            Render();
        }
        void Choose(DateTime day){
            cursor=day;
            if(!pairing)begin=end=day;
            else if(!begin.HasValue||end.HasValue){begin=day;end=null;}
            else if(day<begin.Value){end=begin;begin=day;}else end=day;
            Render();
        }
        void MoveBy(int step,bool month){
            try{cursor=month?cursor.AddMonths(step):cursor.AddDays(step);}
            catch(ArgumentOutOfRangeException){return;}
            Render();
            var b=cells.FirstOrDefault(c=>c.Tag!=null&&(DateTime)c.Tag==cursor);
            if(b!=null)b.Focus();
        }
        void Render(){
            painting=true;
            var first=new DateTime(cursor.Year,cursor.Month,1);
            int lower=Math.Min(first.Year,marks.Count>0?marks.Min().Year:first.Year);
            int upper=Math.Max(first.Year,marks.Count>0?marks.Max().Year:first.Year);
            years.Items.Clear();
            for(int i=Math.Max(DateTime.Today.Year,upper);i>=Math.Min(DateTime.Today.Year,lower);i--)years.Items.Add(i);
            years.SelectedItem=first.Year;months.SelectedIndex=first.Month-1;
            painting=false;
            int start=((int)first.DayOfWeek+6)%7;
            for(int i=0;i<42;++i){
                var b=cells[i];int n=i-start+1;
                if(n<1||n>DateTime.DaysInMonth(first.Year,first.Month)){b.Tag=null;b.Visible=false;continue;}
                var d=first.AddDays(n-1);
                bool has=marks.Contains(d),edge=d==begin||d==end;
                ((DayButton)b).Marked=has;
                b.Tag=d;b.Text=n.ToString();b.Visible=true;b.TabStop=d==cursor;
                b.AccessibleName=Key(d)+T(has?" 有记录":" 无记录",has?" with records":" empty");
                b.BackColor=edge?DeskStyle.Blue:(d>begin&&d<end?Color.FromArgb(228,241,251):Color.White);
                b.ForeColor=edge?Color.White:has?DeskStyle.Ink:Color.FromArgb(116,135,155);
                b.FlatAppearance.BorderSize=d==DateTime.Today?1:0;
                b.FlatAppearance.MouseOverBackColor=edge?DeskStyle.Blue:DeskStyle.Wash;
                b.Invalidate();
            }
            bool filled=begin.HasValue&&end.HasValue;
            bool hit=filled&&marks.Any(d=>d>=begin&&d<=end);
            summary.Text=filled?(hit?Caption(new[]{Key(begin.Value),Key(end.Value)}):T("所选日期没有记录","No records in these dates")):
                begin.HasValue?Key(begin.Value)+T("   请选择结束日期","   Pick the end date"):T("蓝点表示有记录","Blue dots mark days with records");
            apply.Enabled=hit;apply.BackColor=hit?DeskStyle.Blue:DeskStyle.Wash;
            apply.ForeColor=hit?Color.White:DeskStyle.Muted;
            range.BackColor=pairing?Color.FromArgb(218,236,250):Color.White;
            range.Text=pairing?T("✓ 自选区间","✓ Range"):T("自选区间","Date range");
        }
    }
}
