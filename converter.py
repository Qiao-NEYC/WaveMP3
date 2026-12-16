from pathlib import Path
import struct
import subprocess
import sys
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from Crypto.Util.strxor import strxor

FROZEN = getattr(sys, "frozen", False)
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT if FROZEN else ROOT / "build"


def ffmpeg():
    if FROZEN:
        return str(next(ROOT.glob("ffmpeg*.exe")))
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def mask(key):
    box = list(range(256))
    c = 0
    for i in range(256):
        c = (box[i] + c + key[i % len(key)]) & 255
        box[i], box[c] = box[c], box[i]
    return bytes(box[(box[j] + box[(box[j] + j) & 255]) & 255]
                 for j in [*range(1, 256), 0])


import base64
import json
from io import BytesIO
from threading import Event
import os
import tempfile
import shutil
from contextlib import ExitStack
from mutagen.id3 import ID3, ID3NoHeaderError, APIC, TIT2, TPE1, TALB, TRCK
from mutagen.flac import FLAC
from mutagen import MutagenError


class Cancelled(Exception):
    pass


def check(stop):
    if stop.is_set():
        raise Cancelled()


def metadata(blob):
    if not blob:
        return {}
    try:
        payload = bytes(x ^ 0x63 for x in blob)[22:]
        cipher = AES.new((ASSETS / "metadata.bin").read_bytes(), AES.MODE_ECB)
        raw = unpad(cipher.decrypt(base64.b64decode(payload)), 16)
        info = json.loads(raw.partition(b":")[2])
        return info if isinstance(info, dict) else {}
    except (ValueError, RecursionError):
        return {}


def tagged(buf, info, cover):
    buf.seek(0)
    try:
        tags = ID3(buf)
    except ID3NoHeaderError:
        tags = ID3()
    artists = info.get("artist") or []
    if isinstance(artists, list):
        artists = " / ".join(str(a[0] if isinstance(a,list) else a)
                             for a in artists if a)
    changed = False
    for cls, text in ((TIT2,info.get("musicName")), (TPE1,artists),
                      (TALB,info.get("album")), (TRCK,info.get("trackNumber"))):
        if text and cls.__name__ not in tags:
            tags.add(cls(encoding=1, text=[str(text)]))
            changed = True
    if cover.startswith((b"\xff\xd8\xff",b"\x89PNG")) and not tags.getall("APIC"):
        mime = "image/png" if cover.startswith(b"\x89PNG") else "image/jpeg"
        tags.add(APIC(encoding=1, mime=mime, type=3, data=cover))
        changed = True
    if not changed:
        return
    buf.seek(0)
    tags.save(buf, v2_version=4)
    buf.flush()


def extract(src, stop, output=None, progress=None):
    with src.open("rb") as f:
        def exact(n):
            data = f.read(n)
            if len(data) != n:
                raise ValueError("文件不完整")
            return data

        def number():
            return struct.unpack("<I", exact(4))[0]

        if exact(10)[:8] != b"CTENFDAM":
            raise ValueError("无效的 NCM 文件头")
        size = number()
        if not 16 <= size <= 65536 or size % 16:
            raise ValueError("密钥段长度异常")
        aes = AES.new((ASSETS / "format.bin").read_bytes(), AES.MODE_ECB)
        try:
            raw = unpad(aes.decrypt(bytes(x ^ 100 for x in exact(size))), 16)
        except ValueError:
            raise ValueError("密钥段损坏或版本不支持") from None
        if not raw.startswith(b"neteasecloudmusic") or len(raw) <= 17:
            raise ValueError("不支持的 NCM 版本")
        stream = mask(raw[17:])
        length = number()
        if length > 16*1024*1024:
            raise ValueError("元数据长度异常")
        info = metadata(exact(length))
        exact(5)
        reserved, used = number(), number()
        if used > 32*1024*1024:
            raise ValueError("封面长度异常")
        cover = exact(used)
        f.seek(max(0, reserved-used), 1)
        chunk = stream * 4096
        audio = output if output is not None else BytesIO()
        total = max(1,os.fstat(f.fileno()).st_size)
        while data := f.read(len(chunk)):
            check(stop)
            audio.write(strxor(data, chunk[:len(data)]))
            if progress:
                progress(0.35*f.tell()/total)
        audio.seek(0)
        return (audio if output is not None else audio.getvalue()), info, cover


def decode(source, output, stop, rate, progress):
    source.seek(0,2)
    size = max(1,source.tell())
    source.seek(0)
    args = [ffmpeg(), "-v","error","-xerror","-threads","1","-i","pipe:0","-map","0:a:0"]
    args += (["-map_metadata","-1","-c:a","libmp3lame","-b:a",rate+"k","-f","mp3","pipe:1"]
             if output else ["-f","null","-"])
    with subprocess.Popen(args, stdin=source, stdout=output or subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        while proc.poll() is None:
            if stop.wait(.05):
                proc.kill()
                raise Cancelled()
            if progress:
                progress(.35 + .55*min(1,source.tell()/size))
    check(stop)
    if proc.returncode:
        raise ValueError("音频解码失败，文件可能损坏")


def convert(src, directory, stop=None, *, target=None, rate="320", progress=None,
            keep_tags=True, keep_cover=True):
    target = target or directory / (src.stem + ".mp3")
    if target.is_dir():
        raise IsADirectoryError("目标位置存在同名文件夹")
    if target.exists():
        return "已跳过"
    stop = stop or Event()
    check(stop)
    with ExitStack() as stack:
        def scratch():
            return stack.enter_context(tempfile.TemporaryFile(dir=directory))
        raw, info, cover = extract(src, stop, scratch(), progress)
        head = raw.read(4)
        mp3 = head.startswith(b"ID3") or (len(head)>=2 and head[0]==255 and head[1]&230==226)
        if not mp3 and head != b"fLaC":
            raise ValueError("音频缺失或格式不支持")
        if not mp3:
            raw.seek(0)
            try:
                flac = FLAC(raw)
                for key, field in (("musicName","title"), ("artist","artist"),
                                   ("album","album"), ("trackNumber","tracknumber")):
                    if flac.get(field):
                        info[key] = " / ".join(flac[field])
                if flac.pictures:
                    cover = flac.pictures[0].data
            except MutagenError:
                pass
        check(stop)
        audio = raw if mp3 else scratch()
        decode(raw, None if mp3 else audio, stop, rate, progress)
        if not mp3:
            raw.close()
        check(stop)
        if keep_tags or keep_cover:
            tagged(audio, info if keep_tags else {}, cover if keep_cover else b"")
        audio.seek(0,2)
        if audio.tell() < 32:
            raise ValueError("输出音频为空")
        if not mp3:
            decode(audio,None,stop,rate,None)
        audio.seek(0)
        check(stop)
        # Only the final commit runs without cancellation. Windows rename refuses overwrite.
        with tempfile.NamedTemporaryFile(dir=directory,prefix=".wave-",suffix=".part",delete=False) as staged:
            shutil.copyfileobj(audio,staged,1024*1024)
            staged.flush()
            os.fsync(staged.fileno())
        try:
            os.rename(staged.name,target)
        except FileExistsError:
            return "已跳过"
        return "已完成"
