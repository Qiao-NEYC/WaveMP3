from converter import *
from Crypto.Util.Padding import pad
from uuid import uuid4

root = ROOT / "build" / uuid4().hex
root.mkdir(parents=True)
if not all((ASSETS/name).is_file() for name in ("format.bin","metadata.bin")):
    if len(sys.argv)>1:
        raise RuntimeError("Local resources are required to test the packaged EXE")
    import converter
    import secrets
    ASSETS=converter.ASSETS=root
    for name in ("format.bin","metadata.bin"):
        (root/name).write_bytes(secrets.token_bytes(16))
    print("Synthetic resources only")
def le(n):
    return struct.pack("<I", n)

def wrap(audio, blob=b"abc", cover=b""):
    key = bytes(range(1, 64))
    enc = AES.new((ASSETS / "format.bin").read_bytes(), AES.MODE_ECB).encrypt(pad(b"neteasecloudmusic"+key,16))
    b = list(range(256))
    c = 0
    for i in range(256):
        c = (c + b[i] + key[i % len(key)]) % 256
        b[c], b[i] = b[i], b[c]
    payload = bytearray(audio)
    for i in range(len(audio)):
        j = (i+1)%256
        payload[i] ^= b[(b[j]+b[(j+b[j])%256])%256]
    return (b"CTENFDAM00"+le(len(enc))+bytes(v^100 for v in enc)+le(len(blob))+blob+bytes(5)+le(len(cover)+4)+le(len(cover))+cover+bytes(4)+payload)

for fmt in ("mp3","flac"):
    audio = subprocess.check_output([ffmpeg(),"-v","error","-f","lavfi","-i","sine=duration=2","-f",fmt,"-"])
    src = root / ("试听 "+fmt+".NCM")
    src.write_bytes(wrap(audio))
    if len(sys.argv)>1:
        subprocess.run([sys.argv[1],"--batch",root,src], check=True,timeout=90)
    else:
        assert convert(src,root) == "已完成"
    out = src.with_suffix(".mp3")
    assert convert(src,root) == "已跳过"
    if fmt=="mp3":
        assert out.read_bytes()==audio
    subprocess.run([ffmpeg(),"-v","error","-xerror","-f","mp3","-i",out,"-f","null","-"],check=True)
    print(fmt,out.stat().st_size)
bad=root/"bad.ncm"
bad.write_bytes(b"CTENFDAM")
try:
    convert(bad,root)
except ValueError:
    assert not bad.with_suffix(".mp3").exists()
else:
    raise AssertionError()
from PIL import Image
picture=BytesIO()
Image.new("RGB",(8,8),"green").save(picture,format="PNG")
cover=picture.getvalue()
cipher=AES.new((ASSETS/"metadata.bin").read_bytes(),AES.MODE_ECB)
plain=b"music:"+json.dumps({"musicName":"测试","artist":[["朋友",12],["二",23]],"album":"专辑"}).encode()
blob=bytes(x^99 for x in b"163 key(Don't modify):"+base64.b64encode(cipher.encrypt(pad(plain,16))))
folder=root/"tags"
folder.mkdir()
for fmt in ("mp3","flac"):
    src=folder/(fmt+".ncm")
    src.write_bytes(wrap(extract(root/("试听 "+fmt+".NCM"),Event())[0],blob,cover))
    if len(sys.argv)>1:
        subprocess.run([sys.argv[1],"--batch",folder,src],check=True,timeout=90)
    else:
        convert(src,folder)
    tags=ID3(src.with_suffix(".mp3"))
    assert str(tags["TIT2"])=="测试" and str(tags["TPE1"])=="朋友 / 二"
    assert str(tags["TALB"])=="专辑" and tags.getall("APIC")[0].data==cover
print("Tags PASS")


