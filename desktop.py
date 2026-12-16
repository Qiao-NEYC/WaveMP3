import os
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import engine


class Desktop:
    def setup(self):
        self.undo_stack=[]
        self.targets={}
        self.relative={}
        self.sort_key=None
        self.tooltip=None
        self.tip_timer=None
        self.restore_jobs={}
        self.menu.add_separator()
        self.menu.add_command(label="打开源文件所在目录",command=lambda:self.reveal(False))
        self.menu.add_command(label="打开输出目录",command=lambda:self.reveal(True))
        self.menu.add_command(label="撤销移除",accelerator="Ctrl+Z",command=self.undo)
        for key,action in (("a",self.select_all),("o",self.files),("O",self.folder),("z",self.undo)):
            def shortcut(event,fn=action):
                if not self.busy and self.r.grab_current() is None:
                    fn()
                return "break"
            self.r.bind("<Control-"+key+">",shortcut)
        self.tree.bind("<Motion>",self.hover)
        self.tree.bind("<Leave>",self.hide_tip)
        self.tree.bind("<ButtonPress>",self.hide_tip,add="+")
        for col in self.tree["columns"]:
            self.tree.heading(col,command=lambda c=col:self.sort(c))
        geometry=engine.read(self.home/"window.json")
        values=[geometry.get(k) for k in ("width","height","x","y")]
        if all(type(v) is int for v in values):
            width,height,x,y=values
            width=min(max(width,600),self.r.winfo_screenwidth())
            height=min(max(height,400),self.r.winfo_screenheight()-60)
            x=max(0,min(x,self.r.winfo_screenwidth()-width))
            y=max(0,min(y,self.r.winfo_screenheight()-height-60))
            self.r.geometry(f"{width}x{height}+{x}+{y}")
            if geometry.get("zoomed"):
                self.r.state("zoomed")
        self.r.bind("<Configure>",self.track_window,add="+")
        self.r.after(1500,self.watch_theme)

    def track_window(self,event):
        if event.widget==self.r and self.r.state()=="normal" and self.r.winfo_width()>100:
            self.geometry=dict(width=self.r.winfo_width(),height=self.r.winfo_height(),
                               x=self.r.winfo_x(),y=self.r.winfo_y())

    def save_window(self):
        g=getattr(self,"geometry",engine.read(self.home/"window.json"))
        g["zoomed"]=self.r.state()=="zoomed"
        try:
            engine.save(self.home/"window.json",g)
        except OSError:
            self.status.configure(text="窗口位置无法保存")

    def select_all(self):
        self.tree.focus_set()
        self.tree.selection_set(*self.tree.get_children())

    def snapshot(self,items):
        if items:
            self.undo_stack.append([(self.tree.index(i),self.paths[i],self.tree.set(i,"state"),
                                    self.details.get(i),self.targets.get(i)) for i in items])
            self.undo_stack=self.undo_stack[-10:]

    def undo(self):
        if self.busy or not self.undo_stack:
            return
        restored=[]
        for index,path,state,detail,target in sorted(self.undo_stack.pop()):
            if path in self.paths.values():
                continue
            self.add([path])
            item=next(reversed(self.paths))
            self.tree.move(item,"",index)
            self.tree.set(item,"state",state)
            self.tree.item(item,tags=(state,))
            if detail:
                self.details[item]=detail
            if target:
                self.targets[item]=target
            restored.append(item)
        if restored:
            self.tree.selection_set(*restored)
            self.tree.see(restored[0])
            self.tree.focus_set()

    def reveal(self,output):
        item=self.tree.focus()
        if item not in self.paths:
            return
        folder=(self.targets[item].parent if item in self.targets else Path(self.dest.get())) if output else self.paths[item].parent
        try:
            os.startfile(folder)
        except OSError as e:
            messagebox.showerror("无法打开目录",str(e))

    def sort(self,col):
        if self.busy:
            return
        descending=self.sort_key==(col,False)
        self.sort_key=(col,descending)
        def key(item):
            if col=="size":
                try:
                    return self.paths[item].stat().st_size
                except OSError:
                    return -1
            return self.tree.set(item,col).casefold()
        for index,item in enumerate(sorted(self.paths,key=key,reverse=descending)):
            self.tree.move(item,"",index)
        for name in self.tree["columns"]:
            title=self.tree.heading(name,"text").rstrip(" ↑↓")
            self.tree.heading(name,text=title+((" ↓" if descending else " ↑") if name==col else ""))

    def hide_tip(self,event=None):
        if self.tip_timer:
            self.r.after_cancel(self.tip_timer)
            self.tip_timer=None
        if self.tooltip:
            self.tooltip.destroy()
            self.tooltip=None

    def hover(self,event):
        self.hide_tip()
        item=self.tree.identify_row(event.y)
        if item and self.tree.identify_column(event.x) in ("#1","#2"):
            def display():
                if item not in self.paths or self.r.grab_current():
                    return
                tip=self.tooltip=tk.Toplevel(self.r)
                tip.overrideredirect(True)
                tk.Label(tip,text=str(self.paths[item]),wraplength=480,padx=10,pady=6,
                         bg=self.color("#262e35"),fg=self.color("#f3f6f8")).pack()
                tip.update_idletasks()
                tip.geometry(f"+{max(0,min(event.x_root,self.r.winfo_screenwidth()-tip.winfo_reqwidth()))}+{event.y_root+18}")
            self.tip_timer=self.r.after(550,display)

    def watch_theme(self):
        if self.prefs["theme"]=="跟随系统" and not self.busy and self.r.grab_current() is None:
            light=engine.system_light()
            if light!=self.light:
                self.light=light
                self.apply_theme()
        self.r.after(1500,self.watch_theme)

    def settings(self):
        c=self.color
        win=tk.Toplevel(self.r)
        win.title("设置")
        win.transient(self.r)
        win.configure(bg=c("#101316"),padx=24,pady=18)
        win.resizable(False,False)
        style=ttk.Style()
        style.configure("Options.TCombobox",padding=5,arrowsize=14,
                        arrowcolor=c("#a0adb7"),bordercolor=c("#2e3a40"),
                        lightcolor=c("#262e35"),darkcolor=c("#262e35"))
        style.map("Options.TCombobox",**{
            key:[("readonly",c(color))] for key,color in (
                ("background","#262e35"),("fieldbackground","#262e35"),
                ("selectbackground","#262e35"),("selectforeground","#f3f6f8"),
                ("foreground","#f3f6f8"))})
        fields={}
        labels=("界面主题","同名文件","并发任务数","FLAC 转 MP3（kbps）","补充歌曲标签","补充专辑封面","文件夹导入")
        for row,(key,values) in enumerate(engine.OPTIONS.items()):
            tk.Label(win,text=labels[row],bg=c("#101316"),fg=c("#f3f6f8"),font=("Microsoft YaHei UI",10)).grid(row=row,column=0,sticky="w",pady=9,padx=(0,24))
            var=fields[key]=tk.StringVar(value=self.prefs[key])
            ttk.Combobox(win,style="Options.TCombobox",state="readonly",textvariable=var,values=values,width=15,font=("Microsoft YaHei UI",10)).grid(row=row,column=1,sticky="ew")
        def save():
            prefs={k:v.get() for k,v in fields.items()}
            try:
                engine.save(self.home/"settings.json",prefs)
            except OSError as e:
                return messagebox.showerror("无法保存设置",str(e),parent=win)
            self.prefs=prefs
            self.light=engine.system_light() if prefs["theme"]=="跟随系统" else prefs["theme"]=="浅色"
            self.apply_theme()
            win.destroy()
        def export():
            path=filedialog.asksaveasfilename(parent=win,initialfile=time.strftime("WaveMP3-%Y%m%d-%H%M%S.json"),defaultextension=".json")
            if path:
                try:
                    engine.export_log(self.home/"diagnostics.json",Path(path))
                except OSError as e:
                    messagebox.showerror("请选择新的文件名",str(e),parent=win)
        def reset():
            for key,var in fields.items():
                var.set(engine.DEFAULTS[key])
        bar=tk.Frame(win,bg=c("#101316"))
        bar.grid(row=len(fields),columnspan=2,sticky="ew",pady=(20,0))
        for title,cmd in (("导出诊断",export),("恢复默认",reset),("保存",save)):
            tk.Button(bar,text=title,command=cmd,bg=c("#60efb0" if cmd==save else "#262e35"),
                      fg=c("#101316" if cmd==save else "#f3f6f8"),relief="flat",padx=12,pady=6).pack(
                          side="right" if cmd==save else "left",padx=4)
        win.bind("<Escape>",lambda e:win.destroy())
        win.update_idletasks()
        win.geometry(f"+{max(0,self.r.winfo_rootx()+(self.r.winfo_width()-win.winfo_width())//2)}+{max(0,self.r.winfo_rooty()+(self.r.winfo_height()-win.winfo_height())//2)}")
        win.grab_set()
        return win

