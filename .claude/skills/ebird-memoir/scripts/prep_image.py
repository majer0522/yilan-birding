#!/usr/bin/env python3
"""把使用者給的色鉛筆插圖整理成網頁用的 WebP。

做的事：把紙張底色調成純白（網頁上用 mix-blend-mode:multiply 和卡片底色融合）、
裁掉多餘留白、四周留 4% 白邊、補成 3:2、縮成指定大小。整隻動物都會保留，不會被裁切。

用法：
  python3 -I prep_image.py 原圖.png img/owl.webp              # 卡片用，預設 780x520
  python3 -I prep_image.py 原圖.png img/hero.webp --size 1200x800   # 開頭主視覺
  python3 -I prep_image.py 九宮格.png img/x.webp --box 0,0,512,341  # 先從大圖切出一格
"""
import argparse
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument('src'); ap.add_argument('dst')
ap.add_argument('--size', default='780x520')
ap.add_argument('--box', help='x0,y0,x1,y1：先從原圖切出這一塊')
ap.add_argument('--pad', type=float, default=0.04)
a = ap.parse_args()
W, H = map(int, a.size.lower().split('x'))

im = Image.open(a.src).convert('RGB')
if a.box:
    im = im.crop(tuple(int(v) for v in a.box.split(',')))
px = np.asarray(im).astype(float)
edge = np.concatenate([px[:4].reshape(-1, 3), px[-4:].reshape(-1, 3), px[:, :4].reshape(-1, 3), px[:, -4:].reshape(-1, 3)])
paper = np.median(edge, axis=0)
px = np.clip(px * 255 / np.maximum(paper, 1), 0, 255)
im = Image.fromarray(px.astype('uint8'))
ink = (255 * 3 - px.sum(2)) > 40
ys = np.where(ink.mean(1) > 0.004)[0]; xs = np.where(ink.mean(0) > 0.004)[0]
im = im.crop((xs[0], ys[0], xs[-1] + 1, ys[-1] + 1))
w, h = im.size; p = int(max(w, h) * a.pad); w2, h2 = w + 2 * p, h + 2 * p
r = W / H
nw, nh = (w2, round(w2 / r)) if w2 / h2 > r else (round(h2 * r), h2)
canvas = Image.new('RGB', (nw, nh), (255, 255, 255))
canvas.paste(im, ((nw - w) // 2, (nh - h) // 2))
canvas.resize((W, H), Image.LANCZOS).save(a.dst, quality=88, method=6)
print(f'{a.dst}  {W}x{H}  原圖紙色 {paper.round().tolist()}')
