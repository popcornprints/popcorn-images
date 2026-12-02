"""Crop a Printify flat-lay mockup down to the printed design, keeping the shirt as background."""
import sys, numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

def crop(src, dst, out=1200, pad=0.10):
    im = Image.open(src).convert('RGB')
    W, H = im.size
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(2))).astype(int)
    # background = corners
    bg = np.median(np.concatenate([a[:20,:20].reshape(-1,3), a[:20,-20:].reshape(-1,3)]), 0)
    shirt = np.abs(a - bg).sum(2) > 45
    shirt = ndimage.binary_opening(shirt, iterations=3)
    # shirt colour = median of shirt pixels in torso band below chest
    ys, xs = np.nonzero(shirt)
    sc = np.median(a[shirt], 0)
    design = (np.abs(a - sc).sum(2) > 60) & shirt
    # only look in central chest/torso region, away from sleeves and collar
    m = np.zeros_like(design)
    x0, x1 = int(W*0.25), int(W*0.75)
    y0, y1 = int(ys.min() + (ys.max()-ys.min())*0.12), int(ys.max() - (ys.max()-ys.min())*0.05)
    m[y0:y1, x0:x1] = True
    design &= m
    design = ndimage.binary_opening(design, iterations=2)
    lab, n = ndimage.label(ndimage.binary_dilation(design, iterations=15))
    if n == 0:
        box = (int(W*0.3), int(H*0.25), int(W*0.7), int(H*0.65))
    else:
        sizes = ndimage.sum(design, lab, range(1, n+1))
        keep = [i+1 for i, s in enumerate(sizes) if s > sizes.max()*0.05]
        dy, dx = np.nonzero(np.isin(lab, keep) & design)
        box = (dx.min(), dy.min(), dx.max(), dy.max())
    bx0, by0, bx1, by1 = box
    side = max(bx1-bx0, by1-by0) * (1 + 2*pad)
    side = max(side, W*0.30)
    cx, cy = (bx0+bx1)/2, (by0+by1)/2
    l, t = cx-side/2, cy-side/2
    l = min(max(l, 0), W-side); t = min(max(t, 0), H-side)
    c = im.crop((int(l), int(t), int(l+side), int(t+side)))
    c = c.resize((out, out), Image.LANCZOS)
    c.save(dst, quality=90)
    return W, H, box, int(side)

if __name__ == '__main__':
    print(crop(sys.argv[1], sys.argv[2]))
