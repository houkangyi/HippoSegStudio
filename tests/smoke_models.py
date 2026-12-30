"""冒烟测试：验证封装后的 2D / 3D 模型可加载、可推理。"""
import sys, time, os, glob
sys.path.insert(0, r"D:\Grade two master\hipseg-system")
from hipseg.core import Segmenter2D, Segmenter3D, load_volume
from PIL import Image

print("--- 2D BEA-UNet v5 smoke test ---", flush=True)
t = time.time()
s2 = Segmenter2D("2d_bea5")
print("load sec", round(time.time() - t, 1), s2.device, s2.model_name, flush=True)
p = r"D:\Grade two master\minipaper\Attention u-net\data\ADNI4\Left\test\original"
f = sorted(os.listdir(p))[0]
t = time.time()
mask, prob = s2.predict(Image.open(os.path.join(p, f)).convert("RGB"))
print("infer sec", round(time.time() - t, 1), "mask", mask.shape,
      "fg px", int(mask.sum()), "prob max", round(float(prob.max()), 3), flush=True)

print("--- 3D RAB-UNet smoke test ---", flush=True)
t = time.time()
s3 = Segmenter3D("3d_rabunet", patch=64, stride=32)
print("load sec", round(time.time() - t, 1), s3.device, s3.model_name, flush=True)
p3 = r"D:\Grade two master\minipaper\3D RAB-UNet\data\cache\sub-719225.npz"
if not os.path.exists(p3):
    p3 = glob.glob(r"D:\Grade two master\minipaper\3D RAB-UNet\data\cache\sub-*.npz")[0]
img, meta = load_volume(p3)
print("vol", img.shape, "spacing", meta["spacing"], flush=True)
t = time.time()
lab = s3.predict(img)
print("infer sec", round(time.time() - t, 1),
      "labels", [(i, int((lab == i).sum())) for i in range(3)], flush=True)
print("SMOKE OK", flush=True)
