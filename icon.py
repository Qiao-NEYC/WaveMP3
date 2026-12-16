from PIL import Image, ImageDraw
im = Image.new("RGBA", (256, 256))
d = ImageDraw.Draw(im)
d.rounded_rectangle((0,0,255,255), 58, "#60efb0")
for i,h in enumerate([24,54,83,42,64,25]):
    x=38+i*32
    d.rounded_rectangle((x,128-h,x+19,128+h),10,"#10211e")
im.save("wave.ico",sizes=[(s,s) for s in (16,24,32,48,64,128,256)])
