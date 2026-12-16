import ctypes
import time
from concurrent.futures import ThreadPoolExecutor
from desktop import Desktop
import engine
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinterdnd2 import TkinterDnD, DND_FILES
from converter import ROOT, Path, convert, sys, Cancelled

BG, PANEL, GREEN, WHITE, DIM = "#101316","#191e23","#60efb0","#f3f6f8","#a0adb7"
FONT = "Microsoft YaHei UI"
SETTINGS = Path(os.getenv("LOCALAPPDATA", Path.home())) / "WaveMP3" / "output.txt"
LIGHT = {
    BG:"#f2f6f5", PANEL:"#ffffff", GREEN:"#007353", WHITE:"#182d29", DIM:"#526763",
    "#262e35":"#dfeae7", "#37454f":"#cce1db", "#91f6cb":"#005a42",
    "#2e3a40":"#ccdad6", "#327961":"#73bca5", "#476c60":"#d3ebe4",
    "#25473e":"#bcebdc", "#30373e":"#dae4e1", "#22292f":"#e4eeeb",
    "#f7ca78":"#905800", "#ff988b":"#b02d21", "#ffaca1":"#ab372c",
}


def saved_theme():
    try:
        return SETTINGS.with_name("theme.txt").read_text(encoding="utf8").strip() == "light"
    except (OSError, UnicodeError):
        return False


def last_path():
    try:
        path = Path(SETTINGS.read_text(encoding="utf8").strip())
        if path.is_absolute() and path.name.casefold() == "wavemp3":
            return path
    except (ValueError, OSError):
        pass
    return Path.home() / "Music" / "WaveMP3"


def file_size(path):
    try:
        size = path.stat().st_size
    except OSError:
        return "无法读取"
    if size < 1024:
        return f"{size} B"
    for unit in ("KB", "MB", "GB", "TB"):
        size /= 1024
        if size < 1024 or unit == "TB":
            return f"{size:.2f} {unit}"


def output_folder(directory):
    path = Path(directory)
    return path if path.name.casefold() == "wavemp3" else path / "WaveMP3"


class Window(Desktop):
    def __init__(self, r):
        self.r = r
        self.home = SETTINGS.parent
        self.prefs = engine.preferences(self.home/"settings.json")
        if not (self.home/"settings.json").exists() and saved_theme():
            self.prefs["theme"]="浅色"
        self.light = engine.system_light() if self.prefs["theme"]=="跟随系统" else self.prefs["theme"]=="浅色"
        r.title("WaveMP3  ·  NCM 转 MP3  ·  1.6")
        r.iconbitmap(str(ROOT / "wave.ico"))
        r.configure(bg=BG)
        scale = r.winfo_fpixels("1i") / 96
        r.geometry(f"{min(int(920*scale),r.winfo_screenwidth()-60)}x{int(580*scale)}")
        r.minsize(int(670*scale),int(480*scale))
        self.paths = {}
        self.details = {}
        self.events = queue.Queue()
        self.buttons = []
        self.busy = False
        self.stop = threading.Event()
        self.dest = tk.StringVar(value=str(last_path()))
        def row(pad=0):
            frame = tk.Frame(r,bg=BG)
            frame.pack(fill="x",padx=28,pady=pad)
            return frame

        def label(parent, title, size=10, color=DIM, bold=False):
            return tk.Label(parent,text=title,font=(FONT,size,"bold" if bold else "normal"),
                            fg=color,bg=BG,anchor="w")

        def button(parent,title,action,side="left",primary=False):
            b = tk.Button(parent,text=title,command=action,font=(FONT,10,"bold"),
                          bg=GREEN if primary else "#262e35",fg=BG if primary else WHITE,
                          relief="flat",bd=0,padx=18,pady=8,cursor="hand2",
                          activebackground="#91f6cb",activeforeground=BG)
            b.pack(side=side,padx=(0,8) if side=="left" else 0)
            self.buttons.append(b)
            b.bind("<Enter>",lambda e: b.config(bg=self.color("#91f6cb" if primary else "#37454f")) if not self.busy else None)
            b.bind("<Leave>",lambda e: b.config(bg=self.color(GREEN if primary else "#262e35")) if not self.busy else None)
            return b

        header = row((23,20))
        wave = tk.Canvas(header,width=42,height=42,bg=BG,highlightthickness=0)
        wave.pack(side="left")
        for i,h in enumerate([5,12,17,8,13,5]):
            wave.create_line(4+i*6,21-h,4+i*6,21+h,width=4,fill=GREEN,capstyle="round")
        label(header," WaveMP3",19,WHITE,True).pack(side="left")
        label(header,"  1.6",9).pack(side="left",pady=(8,0))
        button(header,"设置",self.settings,"right").pack_configure(padx=(8,0))
        self.theme_button = button(header,"浅色模式",self.switch_theme,"right")
        label(header,"NCM   →   MP3",10,GREEN,True).pack(side="right",padx=18)
        bar = self.bar = row()
        bar.pack_forget()
        button(bar,"＋  添加文件",self.files)
        button(bar,"添加文件夹",self.folder)
        button(bar,"清空列表",self.clear,"right")
        self.count = label(bar,"0 首")
        self.count.pack(side="right",padx=15)
        bottom = row((14,23))
        bottom.pack_configure(side="bottom")
        self.start = button(bottom,"  开始转换  ",self.toggle,"right",True)
        self.start.config(state="disabled",disabledforeground="#476c60")
        self.status = label(bottom,"0 首",10,WHITE)
        self.status.pack(side="top",fill="x")
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("Horizontal.TProgressbar",background=GREEN,troughcolor="#30373e",
                    borderwidth=0,lightcolor=GREEN,darkcolor=GREEN,thickness=5)
        self.progress = ttk.Progressbar(bottom)
        self.progress.pack(fill="x",padx=(0,20),pady=(8,0))
        output = row()
        output.pack_configure(side="bottom")
        label(output,"保存到  ").pack(side="left")
        button(output,"更改",self.choose,"right")
        button(output,"打开",self.open_folder,"right").pack_configure(padx=8)
        self.path_entry = tk.Entry(output,textvariable=self.dest,state="readonly",readonlybackground=PANEL,
                                   fg=WHITE,relief="flat",font=(FONT,10))
        self.path_entry.pack(fill="both",expand=True,ipadx=6)
        body = self.body = tk.Frame(r,bg=PANEL)
        body.pack(fill="both",expand=True,padx=28,pady=14)
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=WHITE,
                    borderwidth=0,rowheight=int(36*scale),font=(FONT,10))
        s.map("Treeview",background=[("selected","#25473e")],foreground=[("selected",WHITE)])
        s.configure("Treeview.Heading",background="#22292f",foreground=DIM,
                    font=(FONT,9),padding=7,relief="flat")
        self.tree = ttk.Treeview(body,columns=("file","path","size","state"),show="headings")
        for col,title,width in [("file","曲目",215),("path","源文件路径",380),
                                ("size","文件大小",110),("state","状态",100)]:
            self.tree.heading(col,text=title,anchor="w")
            self.tree.column(col,width=int(width*scale),minwidth=int(90*scale),
                             stretch=col in ("file","path"))
        scroll = ttk.Scrollbar(body,command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.tree.pack(fill="both",expand=True)
        self.tree.tag_configure("已完成",foreground=GREEN)
        self.tree.tag_configure("已跳过",foreground="#f7ca78")
        self.tree.tag_configure("失败",foreground="#ff988b")
        self.tree.bind("<Double-1>",self.detail)
        self.menu = tk.Menu(self.tree,tearoff=False,font=(FONT,10))
        self.menu.add_command(label="从列表移除",accelerator="Delete",command=self.remove_selected)
        self.tree.bind("<Button-3>",self.context_menu)
        self.tree.bind("<Delete>",self.remove_selected)
        self.empty = tk.Frame(body,bg=PANEL,highlightthickness=1,highlightbackground="#2e3a40")
        self.empty.place(relwidth=1,relheight=1)
        center = tk.Frame(self.empty,bg=PANEL)
        center.place(relx=.5,rely=.49,anchor="center")
        visual = tk.Canvas(center,width=250,height=76,bg=PANEL,highlightthickness=0)
        visual.pack()
        levels = [2,4,7,4,10,16,8,5,14,22,11,7,19,31,18,25,12,8,17,23,14,6,10,14,8,4,6,3,2]
        for i,h in enumerate(levels):
            x = 13+i*8
            visual.create_line(x,38-h,x,38+h,width=4,capstyle="round",
                               fill=GREEN if 7<i<21 else "#327961")
        tk.Label(center,text="拖入 NCM 文件或文件夹",font=(FONT,15,"bold"),
                 fg=WHITE,bg=PANEL).pack(pady=(5,22))
        actions = tk.Frame(center,bg=PANEL)
        actions.pack()
        button(actions,"＋  添加文件",self.files)
        button(actions,"添加文件夹",self.folder)
        r.drop_target_register(DND_FILES)
        r.dnd_bind("<<Drop>>", self.drop)
        r.after_idle(self.path_entry.xview_moveto, 1)
        r.protocol("WM_DELETE_WINDOW",self.close)
        self.setup()
        self.theme_widgets = list(self.theme_targets(r))
        self.apply_theme()

    def color(self, dark):
        return LIGHT.get(dark,dark) if self.light else dark

    def theme_targets(self, widget):
        # Record original colors once so switching does not reset queue or focus.
        if not isinstance(widget,ttk.Widget):
            options = ("background","foreground","activebackground","activeforeground",
                       "disabledforeground","readonlybackground","highlightbackground")
            colors = {key: str(widget.cget(key)) for key in options if key in widget.keys()}
            yield widget, {k:v for k,v in colors.items() if v in LIGHT}
            if isinstance(widget,tk.Canvas):
                for item in widget.find_all():
                    yield (widget,item), {"fill":widget.itemcget(item,"fill")}
        for child in widget.winfo_children():
            yield from self.theme_targets(child)

    def apply_theme(self):
        c = self.color
        for target, colors in self.theme_widgets:
            opts = {key:c(value) for key,value in colors.items()}
            if isinstance(target,tuple):
                target[0].itemconfigure(target[1],**opts)
            elif opts:
                target.configure(**opts)
        self.theme_button.config(text="深色模式" if self.light else "浅色模式")
        self.menu.configure(bg=c(PANEL),fg=c(WHITE),activebackground=c("#25473e"),activeforeground=c(WHITE))
        style = ttk.Style()
        style.configure("Treeview",background=c(PANEL),fieldbackground=c(PANEL),foreground=c(WHITE))
        style.map("Treeview",background=[("selected",c("#25473e"))],foreground=[("selected",c(WHITE))])
        style.configure("Treeview.Heading",background=c("#22292f"),foreground=c(DIM))
        style.configure("Horizontal.TProgressbar",background=c(GREEN),troughcolor=c("#30373e"),
                        lightcolor=c(GREEN),darkcolor=c(GREEN))
        for state,color in (("已完成",GREEN),("已跳过","#f7ca78"),("失败","#ff988b")):
            self.tree.tag_configure(state,foreground=c(color))

    def switch_theme(self):
        self.light = not self.light
        self.prefs["theme"]="浅色" if self.light else "深色"
        self.apply_theme()
        try:
            SETTINGS.parent.mkdir(parents=True,exist_ok=True)
            engine.save(self.home/"settings.json",self.prefs)
            SETTINGS.with_name("theme.txt").write_text("light" if self.light else "dark",encoding="utf8")
        except OSError:
            self.status.config(text="已切换主题，无法保存偏好")

    def context_menu(self,event):
        item = self.tree.identify_row(event.y)
        if self.busy or not item:
            return
        self.tree.focus_set()
        if item not in self.tree.selection():
            self.tree.selection_set(item)
        self.tree.focus(item)
        try:
            self.menu.tk_popup(event.x_root,event.y_root)
        finally:
            self.menu.grab_release()

    def remove_selected(self,event=None):
        selected = self.tree.selection()
        if self.busy or not selected:
            return "break"
        self.snapshot(selected)
        index = self.tree.index(selected[0])
        self.tree.delete(*selected)
        for item in selected:
            self.paths.pop(item)
            self.targets.pop(item,None)
            self.details.pop(item,None)
        if not self.paths:
            self.clear()
        else:
            next_item = self.tree.get_children()[min(index,len(self.paths)-1)]
            self.tree.focus(next_item)
            self.tree.selection_set(next_item)
            self.count.config(text=f"{len(self.paths)} 首")
            self.status.config(text=f"已从列表移除 {len(selected)} 首")
            self.progress["value"] = 0
        return "break"

    def drop(self, event):
        if self.busy:
            return "refuse_drop"
        self.import_paths(self.r.tk.splitlist(event.data))
        return "copy"

    def import_paths(self, paths):
        found = []
        try:
            for name in paths:
                p = Path(name)
                if p.is_dir():
                    for x in sorted(p.rglob("*.ncm")):
                        if x.is_file():
                            if x not in self.relative:
                                self.relative[x]=x.parent.relative_to(p)
                            found.append(x)
                elif p.suffix.lower() == ".ncm" and p.is_file():
                    found.append(p)
        except OSError as e:
            return messagebox.showerror("读取失败", str(e))
        if found:
            self.add(found)
        else:
            self.status.config(text="未找到 NCM 文件")

    def close(self):
        if self.busy:
            self.toggle()
        else:
            self.save_window()
            self.r.destroy()

    def detail(self,event):
        item = self.tree.identify_row(event.y)
        if item:
            messagebox.showinfo("曲目详情", f"{self.paths[item]}\n{self.tree.set(item,'size')}  ·  "
                                f"{self.tree.set(item,'state')}\n{self.details.get(item,'')}")

    def show_results(self):
        c = self.color
        dialog = self.report = tk.Toplevel(self.r)
        dialog.title("转换结果")
        dialog.configure(bg=c(BG))
        dialog.transient(self.r)
        dialog.bind("<Escape>", lambda e: dialog.destroy())
        dialog.bind("<Return>", lambda e: dialog.destroy())
        tk.Label(dialog,text=self.status.cget("text"),font=(FONT,12,"bold"),
                 fg=c(WHITE),bg=c(BG)).pack(anchor="w",padx=22,pady=16)
        actions=tk.Frame(dialog,bg=c(BG))
        actions.pack(side="bottom",fill="x",padx=22,pady=14)
        tk.Button(actions,text="  确定  ",command=dialog.destroy,font=(FONT,10,"bold"),
                  fg=c(BG),bg=c(GREEN),relief="flat",padx=16,pady=6).pack(side="right")
        failed = [i for i in self.batch if self.tree.set(i,"state")=="失败"]
        self.retry_button = None
        if failed:
            def retry():
                dialog.destroy()
                self.run(failed)
            self.retry_button = tk.Button(actions,text=f"重试失败歌曲（{len(failed)}）",command=retry,
                font=(FONT,10,"bold"),fg=c(WHITE),bg=c("#262e35"),relief="flat",padx=14,pady=6)
            self.retry_button.pack(side="right",padx=10)
        frame=tk.Frame(dialog,bg=c(PANEL))
        frame.pack(fill="both",expand=True,padx=22)
        box=self.report_text=tk.Text(frame,width=68,height=min(16,4*len(self.batch)+1),
            wrap="char",font=(FONT,10),bg=c(PANEL),fg=c(WHITE),bd=0,padx=12,pady=8,spacing3=4)
        scroll=ttk.Scrollbar(frame,command=box.yview)
        box.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        box.pack(fill="both",expand=True)
        box.tag_configure("path",foreground=c(DIM))
        for state,title,color in [("失败","失败","#ff988b"),("已跳过","跳过","#f7ca78"),
                                  ("已完成","成功",GREEN),("已取消","已取消",DIM)]:
            items=[i for i in self.batch if self.tree.set(i,"state")==state]
            if not items:
                continue
            box.tag_configure(state,foreground=c(color),font=(FONT,10,"bold"))
            box.insert("end",f"{title}  ·  {len(items)} 首\n",state)
            for item in items:
                box.insert("end",str(self.paths[item])+"\n","path")
                box.insert("end",self.details.get(item,"已取消转换")+"\n\n")
        box.configure(state="disabled")
        dialog.update_idletasks()
        x=self.r.winfo_rootx()+(self.r.winfo_width()-dialog.winfo_reqwidth())//2
        y=self.r.winfo_rooty()+(self.r.winfo_height()-dialog.winfo_reqheight())//2
        dialog.geometry(f"+{max(0,x)}+{max(0,y)}")
        dialog.grab_set()
        dialog.focus_set()

    def files(self):
        self.add(map(Path,filedialog.askopenfilenames(filetypes=[("NCM 音乐","*.ncm")])))

    def folder(self):
        d = filedialog.askdirectory()
        if d:
            self.import_paths([d])

    def add(self,paths):
        seen = set(self.paths.values())
        for p in paths:
            if p not in seen:
                seen.add(p)
                self.paths[self.tree.insert("","end",values=(p.name,str(p),file_size(p),"等待转换"))] = p
        if seen:
            self.empty.place_forget()
            self.bar.pack(before=self.body,fill="x",padx=28)
        self.start.config(state="normal" if seen else "disabled")
        self.count.config(text=f"{len(seen)} 首")
        self.status.config(text="准备就绪" if seen else "0 首")
        self.progress["value"] = 0

    def clear(self):
        if self.busy:
            return
        self.snapshot(self.tree.get_children())
        self.targets.clear()
        self.tree.delete(*self.paths)
        self.paths.clear()
        self.details.clear()
        self.bar.pack_forget()
        self.empty.place(relwidth=1,relheight=1)
        self.add([])

    def choose(self):
        d = filedialog.askdirectory(title="选择保存位置（自动创建 WaveMP3 文件夹）")
        if not d:
            return
        dest = output_folder(d)
        try:
            dest.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            messagebox.showerror("无法创建目录", str(e))
            return
        self.restore_jobs.clear()
        self.dest.set(str(dest))
        try:
            SETTINGS.parent.mkdir(parents=True,exist_ok=True)
            SETTINGS.write_text(str(dest),encoding="utf8")
        except OSError:
            self.status.config(text="本次已更改，无法记住路径")
        self.r.after_idle(self.path_entry.xview_moveto, 1)

    def open_folder(self):
        try:
            Path(self.dest.get()).mkdir(parents=True,exist_ok=True)
            os.startfile(self.dest.get())
        except OSError as e:
            messagebox.showerror("无法打开目录",str(e))

    def toggle(self):
        if self.busy:
            self.stop.set()
            self.start.config(text="正在取消",state="disabled")
        else:
            self.run()

    def run(self,items=None):
        if self.busy:
            return
        if not self.paths:
            return self.files()
        dest = Path(self.dest.get())
        try:
            dest.mkdir(parents=True,exist_ok=True)
        except OSError as e:
            return messagebox.showerror("无法创建目录",str(e))
        self.batch = tuple(self.tree.get_children() if items is None else items)
        sources = {i:self.paths[i] for i in self.batch}
        self.options = self.prefs.copy()
        self.worker_count = engine.workers(self.options)
        mode = self.options["conflict"]
        relative = self.relative if self.options["folders"]=="保留子目录" else {}
        fixed = {i:self.restore_jobs[p] for i,p in sources.items() if p in self.restore_jobs}
        if items is not None:
            fixed.update({i:self.targets[i] for i in self.batch if i in self.targets})
        self.jobs = engine.plan(sources,dest,mode,relative,fixed)
        try:
            engine.preflight(sources,self.jobs,self.worker_count,dest)
        except OSError as exc:
            return messagebox.showerror("转换前检查未通过",str(exc))
        self.targets.update(self.jobs)
        self.restore_jobs.clear()
        self.pending = {i:[str(p),str(self.jobs[i])] for i,p in sources.items()}
        self.dirty = False
        self.recovery_dest = dest
        self.journal_ok=True
        self.checkpoint()
        self.busy = True
        self.stop.clear()
        self.started = time.monotonic()
        self.errors = []
        self.fractions = dict.fromkeys(self.batch,0.0)
        self.weights = {}
        for i,p in sources.items():
            try:
                self.weights[i]=max(1,p.stat().st_size)
            except OSError:
                self.weights[i]=1
        self.total_bytes=sum(self.weights.values())
        self.processed=0
        self.skipped_bytes=0
        self.last_checkpoint=self.started
        self.stats = dict.fromkeys(["已完成","已跳过","失败"],0)
        self.progress.configure(maximum=len(self.batch),value=0)
        for b in self.buttons:
            b.config(state="disabled")
        self.start.config(text="  取消转换  ",state="normal",bg=self.color("#ffaca1"))
        for item in self.batch:
            self.details.pop(item,None)
            self.tree.set(item,"size",file_size(self.paths[item]))
            self.tree.item(item,tags=())
            self.tree.set(item,"state","等待转换")
        threading.Thread(target=self.work,args=(dest,),daemon=True).start()
        self.poll()

    def checkpoint(self):
        if not self.journal_ok:
            return
        try:
            engine.save(self.home/"pending.json",{"dest":str(self.recovery_dest),
                "jobs":list(self.pending.values())} if self.pending else {})
            self.dirty=False
        except OSError:
            self.journal_ok=False

    def recover(self):
        record=engine.read(self.home/"pending.json")
        if not record.get("jobs"):
            return
        try:
            dest=Path(record["dest"])
            jobs={}
            if not dest.is_absolute():
                return
            for source,output in record["jobs"]:
                p,t=Path(source),Path(output)
                if (p.is_absolute() and p.suffix.lower()==".ncm" and t.suffix.lower()==".mp3"
                        and t.is_relative_to(dest) and ".." not in t.parts and not t.exists()):
                    jobs[p]=t
        except (KeyError,ValueError,TypeError,OSError):
            return
        if jobs and messagebox.askyesno("恢复任务",f"上次有 {len(jobs)} 首未完成。恢复到列表？\n输出目录  {dest}"):
            self.dest.set(str(dest))
            self.add(jobs)
            self.restore_jobs=jobs
            self.status.config(text="已恢复未完成的曲目，点击开始转换继续")
        else:
            try:
                engine.save(self.home/"pending.json",{})
            except OSError:
                self.status.config(text="无法更新恢复记录")

    def work(self,dest):
        def process(group):
            for item in group:
                if self.stop.is_set():
                    return
                p,target=self.paths[item],self.jobs[item]
                self.events.put((item,"转换中",""))
                def progress(value):
                    self.events.put((item,"进度",value))
                try:
                    state=convert(p,target.parent,self.stop,target=target,rate=self.options["rate"],
                                  keep_tags=self.options["tags"]=="开启",
                                  keep_cover=self.options["cover"]=="开启",progress=progress)
                    reason="已保存至 " if state=="已完成" else "目标位置已有同名文件，未覆盖 "
                    self.events.put((item,state,reason+str(target)))
                except Cancelled:
                    self.events.put((item,"已取消",""))
                    return
                except Exception as e:
                    self.events.put((item,"错误类型",type(e).__name__))
                    self.events.put((item,"失败",str(e) or type(e).__name__))
        groups={}
        for i in self.batch:
            groups.setdefault(self.jobs[i],[]).append(i)
        try:
            with ThreadPoolExecutor(max_workers=self.worker_count) as pool:
                list(pool.map(process,groups.values()))
        finally:
            self.events.put(None)

    def live_status(self):
        elapsed=max(.001,time.monotonic()-self.started)
        speed=self.processed/elapsed
        remaining=max(0,self.total_bytes-self.processed-self.skipped_bytes)
        eta=int(remaining/speed+0.99) if speed else 0
        label=f"{sum(self.stats.values())} / {len(self.batch)}"
        if speed:
            label+=f"    {speed/1048576:.1f} MB/s    预计剩余 {eta//60:02}:{eta%60:02}"
        else:
            label+="    正在处理…"
        self.status.config(text=label)
        self.progress["value"]=len(self.batch)*(self.processed+self.skipped_bytes)/self.total_bytes

    def poll(self):
        while not self.events.empty():
            msg = self.events.get()
            if msg is None:
                self.busy = False
                for b in self.buttons:
                    b.config(state="normal")
                self.start.config(text="  开始转换  ",bg=self.color(GREEN))
                left = len(self.batch)-sum(self.stats.values())
                if left:
                    for item in self.batch:
                        if self.tree.set(item,"state")=="等待转换":
                            self.tree.set(item,"state","已取消")
                self.status.config(text=(f"已取消 {left}    " if left else "")+"    ".join(f"{k} {v}" for k,v in self.stats.items()))
                self.checkpoint()
                try:
                    engine.diagnostic(self.home/"diagnostics.json",dict(self.stats,已取消=left),
                                      self.errors,time.monotonic()-self.started,self.worker_count)
                except OSError:
                    self.status.config(text=self.status.cget("text")+"  诊断未保存")
                if not self.journal_ok:
                    self.status.config(text=self.status.cget("text")+"  恢复记录不可用")
                self.show_results()
                return
            item,state,detail = msg
            if state=="错误类型":
                self.errors.append(detail)
                continue
            if state=="进度":
                self.processed+=(detail-self.fractions[item])*self.weights[item]
                self.fractions[item]=detail
                continue
            self.tree.set(item,"state",state)
            if detail:
                self.details[item]=detail
            self.tree.item(item,tags=(state,))
            if state in self.stats:
                self.stats[state] += 1
                self.pending.pop(item,None)
                self.dirty=True
                if state=="已跳过":
                    self.skipped_bytes+=self.weights[item]
                else:
                    self.processed+=(1-self.fractions[item])*self.weights[item]
                self.progress["value"] = sum(self.stats.values())
            elif state == "转换中":
                self.tree.see(item)
        if self.dirty and time.monotonic()-self.last_checkpoint>1:
            self.checkpoint()
            self.last_checkpoint=time.monotonic()
        self.live_status()
        self.r.after(80,self.poll)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--batch"]:
        for src in sys.argv[3:]:
            convert(Path(src),Path(sys.argv[2]))
    else:
        ctypes.windll.user32.SetProcessDPIAware()
        if not engine.primary():
            sys.exit(0)
        root = TkinterDnD.Tk()
        window=Window(root)
        root.after(200,window.recover)
        root.mainloop()
