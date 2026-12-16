"""Regression tests use unique, local synthetic fixtures under build/."""
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from threading import Event, Lock
from uuid import uuid4
import time
import main
import engine
import converter

root=main.ROOT/"build"/uuid4().hex
root.mkdir(parents=True)
main.SETTINGS=root/"prefs"/"output.txt"
fixture=max((main.ROOT/"build").rglob("bad.ncm"),key=lambda p:p.stat().st_mtime).parent
if (fixture/"format.bin").exists():
    converter.ASSETS=fixture
sources={}
for i in range(5):
    src=root/str(i)/"同名.ncm"
    src.parent.mkdir()
    src.write_bytes((fixture/"试听 mp3.NCM").read_bytes())
    sources[i]=src
dest=root/"WaveMP3"
dest.mkdir()
jobs=engine.plan(sources,dest,"智能编号",{}, {})
assert len(set(jobs.values()))==5 and jobs[1].name=="同名 (1).mp3"
assert len(set(engine.plan(sources,dest,"跳过",{},{}).values()))==1
with patch.object(engine.shutil,"disk_usage",return_value=SimpleNamespace(free=0)):
    try:
        engine.preflight(sources,jobs,2,dest)
    except OSError as e:
        assert "临时空间" in str(e)
    else:
        raise AssertionError("space check")
stop=Event()
try:
    converter.convert(sources[0],dest,stop,progress=lambda fraction:stop.set())
except converter.Cancelled:
    assert not jobs[0].exists()
else:
    raise AssertionError("cancel")
with patch.object(converter.os,"rename",side_effect=PermissionError()):
    try:
        converter.convert(sources[0],dest)
    except PermissionError:
        assert not jobs[0].exists()
    else:
        raise AssertionError("atomic commit")

r=main.TkinterDnD.Tk()
r.withdraw()
w=main.Window(r)
w.dest.set(str(dest))
w.import_paths([root])
assert len(w.paths)==5
w.sort("path")
w.sort("path")
assert list(w.tree.get_children())==list(reversed(w.paths))
w.select_all()
w.remove_selected()
assert not w.paths
w.undo()
assert len(w.paths)==5
w.prefs["workers"]="2"
lock=Lock()
active=peak=0
def slow(*args,**kwargs):
    global active,peak
    with lock:
        active+=1
        peak=max(peak,active)
    try:
        time.sleep(.1)
        return converter.convert(*args,**kwargs)
    finally:
        with lock:
            active-=1
with patch.object(main,"convert",side_effect=slow):
    w.run()
    assert engine.read(w.home/"pending.json")["jobs"]
    while w.busy:
        r.update()
assert peak==2 and w.stats["已完成"]==5,w.stats
assert not engine.read(w.home/"pending.json")
assert len(list(dest.glob("*.mp3")))==5
w.report.destroy()
assert all(t.exists() is False for t in engine.plan(sources,dest,"自动重命名",{},{}).values())
w.prefs["folders"]="保留子目录"
w.run()
while w.busy:
    r.update()
assert all((dest/str(i)/"同名.mp3").exists() for i in sources)
w.report.destroy()
log=root/"report.json"
engine.export_log(w.home/"diagnostics.json",log)
assert "同名" not in log.read_text(encoding="utf-8-sig") and str(root) not in log.read_text(encoding="utf-8-sig")
w.clear()
resume=dest/"resume.mp3"
engine.save(w.home/"pending.json",dict(dest=str(dest),jobs=[[str(sources[0]),str(resume)],[str(sources[1]),str(jobs[1])]]))
with patch.object(main.messagebox,"askyesno",return_value=True):
    w.recover()
assert len(w.paths)==1 and not w.busy
w.run()
while w.busy:
    r.update()
assert resume.is_file()
w.report.destroy()
dialog=w.settings()
boxes=[b for b in dialog.winfo_children() if isinstance(b,main.ttk.Combobox)]
boxes[0].set("跟随系统")
buttons=[b for f in dialog.winfo_children() for b in f.winfo_children() if isinstance(b,main.tk.Button)]
with patch.object(engine,"system_light",return_value=True):
    next(b for b in buttons if b["text"]=="保存").invoke()
assert w.light and engine.preferences(w.home/"settings.json")["theme"]=="跟随系统"
w.geometry=dict(x=5,y=10,width=820,height=610)
w.save_window()
assert engine.read(w.home/"window.json")["width"]==820
r.destroy()
print("Engine PASS")


