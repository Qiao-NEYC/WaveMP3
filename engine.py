"""Local preferences, job planning, diagnostics and Windows integration."""
import ctypes
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import winreg
from collections import Counter

OPTIONS = {
    "theme": ("深色","浅色","跟随系统"),
    "conflict": ("智能编号","自动重命名","跳过"),
    "workers": ("自动","1","2","3","4"),
    "rate": ("320","256","192","128"),
    "tags": ("开启","关闭"),
    "cover": ("开启","关闭"),
    "folders": ("平铺","保留子目录"),
}
DEFAULTS = {k:v[0] for k,v in OPTIONS.items()}


def read(path):
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):
        return {}


def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf8",delete=False) as f:
        json.dump(data,f,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path)


def preferences(path):
    data=read(path)
    return {k:data[k] if data.get(k) in choices else choices[0] for k,choices in OPTIONS.items()}


def system_light():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return bool(winreg.QueryValueEx(key,"AppsUseLightTheme")[0])
    except OSError:
        return False


def primary():
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.CreateMutexW.restype=ctypes.c_void_p
    handle=kernel.CreateMutexW(None,False,r"Local\WaveMP3.Desktop.16")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error()!=183:
        return True  # Windows releases this process-owned handle on exit.
    user=ctypes.windll.user32
    for _ in range(40):
        hwnd=user.FindWindowW("TkTopLevel","WaveMP3  ·  NCM 转 MP3  ·  1.6")
        if hwnd:
            if user.IsIconic(hwnd):
                user.ShowWindow(hwnd,9)
            user.SetForegroundWindow(user.GetLastActivePopup(hwnd))
            break
        time.sleep(.1)
    return False


def workers(prefs):
    return min(2,os.cpu_count() or 1) if prefs["workers"]=="自动" else int(prefs["workers"])


def plan(paths, dest, mode, relative, fixed):
    reserved=set(fixed.values())
    jobs={}
    for item,src in paths.items():
        if item in fixed:
            jobs[item]=fixed[item]
            continue
        folder=dest/relative.get(src,Path())
        target=folder/(src.stem+".mp3")
        number=1
        while target in reserved or (mode=="自动重命名" and target.exists()):
            if mode=="跳过":
                break
            target=folder/f"{src.stem} ({number}).mp3"
            number+=1
        reserved.add(target)
        jobs[item]=target
    return jobs


def estimate(paths,jobs,count):
    sizes=[]
    for item,target in jobs.items():
        if not target.exists():
            try:
                sizes.append(paths[item].stat().st_size)
            except OSError:
                continue
    # Budget the input volume plus concurrent scratch and staging files.
    return sum(sizes)+2*sum(sorted(sizes,reverse=True)[:count])


def preflight(paths,jobs,count,dest):
    folders={p.parent for p in jobs.values()}
    for folder in folders:
        folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            pass
    needed=estimate(paths,jobs,count)
    free=shutil.disk_usage(dest).free
    if free<needed:
        raise OSError(f"预计需要 {needed/1048576:.1f} MB（含临时空间），当前可用 {free/1048576:.1f} MB。请更换目录或减少曲目。")


def diagnostic(path, stats, errors, elapsed, count):
    data=read(path).get("runs",[])
    if not isinstance(data,list):
        data=[]
    data.append({"time":time.strftime("%Y-%m-%d %H:%M:%S"),"version":"1.6",
                 "workers":count,"seconds":round(elapsed,2),"results":stats,
                 "errors":dict(Counter(errors))})
    save(path,{"runs":data[-20:]})


def export_log(path,output):
    with output.open("x",encoding="utf-8-sig") as file:
        json.dump(read(path),file,indent=2,ensure_ascii=False)

