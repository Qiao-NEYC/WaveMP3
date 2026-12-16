from main import *
import main
from uuid import uuid4
from unittest.mock import patch
from types import SimpleNamespace

assert output_folder("D:/") == Path("D:/WaveMP3")
assert output_folder("D:/Music/wavemp3").name == "wavemp3"
base=ROOT/"build"
parent=base/uuid4().hex/"音乐 目录"
parent.mkdir(parents=True)
main.SETTINGS=parent/"prefs"/"output.txt"
dest=parent/"WaveMP3"
r=TkinterDnD.Tk()
r.withdraw()
w=Window(r)
w.clear()
d=max(base.rglob("bad.ncm"),key=lambda p:p.stat().st_mtime).parent
if (d/'format.bin').is_file():
    import converter
    converter.ASSETS=d
for choice in (parent, dest, ''):
    with patch.object(filedialog,"askdirectory",return_value=str(choice)):
        w.choose()
    assert Path(w.dest.get()) == dest and dest.is_dir() and last_path()==dest
with patch.object(filedialog,"askdirectory",return_value=str(base)), patch.object(Path,"mkdir",side_effect=PermissionError()), patch.object(messagebox,"showerror") as error:
    w.choose()
    error.assert_called_once()
    assert Path(w.dest.get()) == dest
event=SimpleNamespace(data="{"+str(d)+"} {"+str(next(d.glob("*.NCM")))+"}")
assert w.drop(event)=="copy" and len(w.paths)==5
r.update()
assert w.bar.winfo_manager()=="pack"
assert not w.light
w.theme_button.invoke()
assert w.light and saved_theme() and r.cget("bg")==LIGHT[BG]
assert last_path()==dest
w.tree.selection_set(*w.paths)
w.toggle()
w.remove_selected()
assert len(w.paths)==5
w.toggle()
while w.busy:
    r.update()
assert '已取消' in w.report_text.get('1.0','end')
w.report.destroy()
assert w.stop.is_set() and sum(w.stats.values())<5
w.toggle()
while w.busy:
    r.update()
assert list(w.stats.values())==[4,0,1],w.stats
for item,path in w.paths.items():
    assert w.tree.set(item,"path")==str(path)
    assert w.tree.set(item,"size")==file_size(path)
assert file_size(d/"bad.ncm")=="8 B"
report=w.report_text.get("1.0","end")
assert "已保存至" in report and "文件不完整" in report
failed=next(i for i,p in w.paths.items() if p.name=="bad.ncm")
completed={i:w.details[i] for i in w.paths if i!=failed}
assert w.report.cget("bg")==LIGHT[BG]
w.retry_button.invoke()
while w.busy:
    r.update()
assert w.batch==(failed,) and list(w.stats.values())==[0,0,1]
assert all(w.details[i]==v for i,v in completed.items())
w.report.destroy()
w.toggle()
while w.busy:
    r.update()
assert list(w.stats.values())==[0,4,1]
assert "已有同名文件" in w.report_text.get("1.0","end")
with patch.object(main,"convert",return_value="已完成") as mocked:
    w.retry_button.invoke()
    while w.busy:
        r.update()
    assert mocked.call_count==1 and mocked.call_args.args==(d/"bad.ncm",dest,w.stop)
assert w.retry_button is None and list(w.stats.values())==[1,0,0]
assert all(w.tree.set(i,"state")=="已跳过" for i in completed)
w.report.destroy()
assert len(list(dest.glob("*.mp3"))) == 4
sources={p:p.read_bytes() for p in w.paths.values()}
outputs={p:p.read_bytes() for p in dest.glob("*.mp3")}
w.theme_button.invoke()
assert not saved_theme() and r.cget("bg")==BG
items=list(w.paths)
w.tree.selection_set(*items[:2])
with patch.object(w.menu,"tk_popup"),patch.object(w.tree,"identify_row",return_value=items[1]):
    w.context_menu(SimpleNamespace(y=10,x_root=10,y_root=10))
    w.menu.invoke(0)
assert list(w.paths)==items[2:]
with patch.object(w.menu,"tk_popup"),patch.object(w.tree,"identify_row",return_value=items[-1]):
    w.context_menu(SimpleNamespace(y=10,x_root=10,y_root=10))
    w.menu.invoke(0)
assert list(w.paths)==items[2:4]
w.tree.selection_set(*w.paths)
assert w.tree.bind("<Delete>")
w.remove_selected()
assert not w.paths and not w.details and w.empty.winfo_manager()=="place"
assert all(p.read_bytes()==b for p,b in {**sources,**outputs}.items())
r.destroy()
print("UI PASS")




