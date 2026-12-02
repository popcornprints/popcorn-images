"""Crop a Printify front flat-lay mockup (1200x1200) to the printed design, keeping the shirt as background."""
import sys, numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

def crop(src, dst, out=1000, pad=0.09):
    im = Image.open(src).convert('RGB')
    W, H = im.size
    k = W / 1200.0
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(2))).astype(int)
    # print area on Printify's Gildan front mockup sits inside this window
    X0, X1, Y0, Y1 = [int(v*k) for v in (395, 805, 330, 960)]
    strips = np.concatenate([a[Y0+60:Y1-100, X0-25:X0-5].reshape(-1, 3),
                             a[Y0+60:Y1-100, X1+5:X1+25].reshape(-1, 3)])
    sc = np.median(strips, 0)
    d = np.abs(a - sc).sum(2)
    design = np.zeros(d.shape, bool)
    design[Y0:Y1, X0:X1] = d[Y0:Y1, X0:X1] > 70
    design = ndimage.binary_opening(design, iterations=3)
    lab, n = ndimage.label(ndimage.binary_dilation(design, iterations=int(18*k)))
    if n == 0:
        box = (X0, Y0, X1, Y0 + (X1-X0))
    else:
        sizes = ndimage.sum(design, lab, range(1, n+1))
        keep = [i+1 for i, s in enumerate(sizes) if s > sizes.max()*0.05]
        dy, dx = np.nonzero(np.isin(lab, keep) & design)
        box = (dx.min(), dy.min(), dx.max(), dy.max())
    bx0, by0, bx1, by1 = box
    side = max(bx1-bx0, by1-by0) * (1 + 2*pad)
    side = max(side, 360*k)
    cx, cy = (bx0+bx1)/2, (by0+by1)/2
    l = min(max(cx-side/2, 0), W-side); t = min(max(cy-side/2, 0), H-side)
    im.crop((int(l), int(t), int(l+side), int(t+side))).resize((out, out), Image.LANCZOS).save(dst, quality=86, optimize=True)
    return tuple(int(v) for v in box), int(side)

def crop_dir(d):
    """Replace every <id>.jpg in d with a close-up <id>-c.jpg (falls back to the original image on any error)."""
    import os, shutil
    from multiprocessing import Pool
    files = [f for f in os.listdir(d) if f.endswith('.jpg') and not f.endswith('-c.jpg')]
    with Pool(os.cpu_count()) as pool:
        res = pool.map(_one, [os.path.join(d, f) for f in files], chunksize=50)
    bad = [r for r in res if r]
    print(f'{d}: cropped {len(files)-len(bad)} of {len(files)}; {len(bad)} kept original')
    for b in bad[:20]: print('  ', b)

def _one(path):
    import os, shutil
    dst = path[:-4] + '-c.jpg'
    try:
        crop(path, dst); err = None
    except Exception as e:
        shutil.copyfile(path, dst); err = f'{os.path.basename(path)}: {e}'
    os.remove(path)
    return err

if __name__ == '__main__':
    if sys.argv[1] == '--dir':
        for d in sys.argv[2:]: crop_dir(d)
    else:
        print(crop(sys.argv[1], sys.argv[2]))
