"""Track main subject per source frame: centre x, head top y, bbox height (pixels in 1080x1920)."""
import subprocess, sys, numpy as np, cv2
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions
import os
S = os.environ.get('VEDIT_DIR', '/tmp/vedit')
W, H = 1080, 1920
src, out = sys.argv[1], sys.argv[2]
seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
    base_options=BaseOptions(model_asset_path=f'{S}/assets/selfie_multiclass.tflite'),
    running_mode=vision.RunningMode.IMAGE, output_confidence_masks=True))
p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', src, '-vf', 'scale=270:480', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                     stdout=subprocess.PIPE)
rows = []; prev = None
while True:
    buf = p.stdout.read(270 * 480 * 3)
    if len(buf) < 270 * 480 * 3: break
    img = np.frombuffer(buf, np.uint8).reshape(480, 270, 3)
    r = seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img)))
    m = 1 - r.confidence_masks[0].numpy_view()
    m = cv2.resize(m, (270, 480)) > 0.5
    n, lab, st, cen = cv2.connectedComponentsWithStats(m.astype(np.uint8))
    if n > 1:
        # choose largest component, prefer one near previous centre
        cand = sorted(range(1, n), key=lambda k: -st[k, cv2.CC_STAT_AREA])[:3]
        if prev is not None:
            cand.sort(key=lambda k: -st[k, cv2.CC_STAT_AREA] / (1 + abs(cen[k][0] * 4 - prev) / 100))
        k = cand[0]
        x, y, w, h, a = st[k]
        ys, xs = np.nonzero(lab[y:y + max(1, h // 6), x:x + w] == k)
        cx = (x + xs.mean()) * 4 if len(xs) else cen[k][0] * 4   # head-ish centre x
        rows.append((cx, y * 4, h * 4)); prev = cx
    else:
        rows.append(rows[-1] if rows else (W / 2, 600, 900))
np.save(out, np.array(rows, np.float32))
print('frames', len(rows))
