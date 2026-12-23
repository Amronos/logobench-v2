import os, re, io, resvg_py, numpy as np
from PIL import Image
os.makedirs('sprites', exist_ok=True)
names = {'gemini':'gemini-color','alibaba':'alibaba-color','meta':'meta-color','deepseek':'deepseek-color','mistral':'mistral-color','xai':'xai','claude':'claude-color','openai':'openai'}
for k,f in names.items():
    s = open(f'logos/{f}.svg').read()
    s = s.replace('width="1em"','width="24"').replace('height="1em"','height="24"').replace('currentColor','#111418')
    s = re.sub(r'<title>.*?</title>','',s)
    png = resvg_py.svg_to_bytes(svg_string=s, width=1024, height=1024)
    im = Image.open(io.BytesIO(bytes(png))).convert('RGBA')
    a = np.array(im)[:,:,3]; ys,xs = np.nonzero(a>8)
    im = im.crop((xs.min(),ys.min(),xs.max()+1,ys.max()+1))
    im.save(f'sprites/{k}.png'); print(k, im.size)
