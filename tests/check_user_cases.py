"""验证用户上传的 ADNI 图用双侧模型能否分割，并对比真值。"""
import sys, os, glob
sys.path.insert(0, r"D:\Grade two master\hipseg-system")
import numpy as np
from PIL import Image
from hipseg.core.infer2d import Segmenter2D
from skimage import measure

SRC = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI"
files = [
    "ADNI_002_S_0295_13722_ACPC_073.jpg",
    "ADNI_003_S_0908_54988_ACPC_071.jpg",
    "ADNI_006_S_4192_258594_ACPC_076.jpg",
    "ADNI_007_S_0101_9602_ACPC_084.jpg",
]

seg = Segmenter2D("2d_bilateral")
print("model:", seg.model_name)

for f in files:
    p = os.path.join(SRC, "test", "img", f)
    if not os.path.exists(p):
        p = os.path.join(SRC, "train", "img", f)
    im = Image.open(p).convert("RGB")
    mask, prob = seg.predict(im)
    comps = sorted([(int(r.area), tuple(int(v) for v in r.bbox))
                    for r in measure.regionprops(measure.label(mask)) if r.area > 10],
                   reverse=True)
    print(f"\n{f}")
    print("  img size", im.size, "fg px", int(mask.sum()), "prob max", round(float(prob.max()), 3),
          "comps(top3)", comps[:3])
    # 真值
    for lp in [os.path.join(SRC, "test", "seg_label", f),
               os.path.join(SRC, "train", "label", f.replace(".jpg", "_L.jpg"))]:
        if os.path.exists(lp):
            gt = np.array(Image.open(lp).convert("L")) > 127
            dice = (2 * (mask & gt).sum() + 1e-6) / (mask.sum() + gt.sum() + 1e-6)
            gtc = sorted([int(r.area) for r in measure.regionprops(measure.label(gt)) if r.area > 10], reverse=True)
            print("  GT", os.path.basename(os.path.dirname(lp)), "gt px", int(gt.sum()), "gt comps", gtc[:3], "Dice", round(float(dice), 4))
