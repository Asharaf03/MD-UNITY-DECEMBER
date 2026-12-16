"""Compose the full edit: jump-cut base + zoom + B-roll + behind-subject text + overlays + SFX."""
import subprocess, os, json, wave
import numpy as np, cv2
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions

import os
S = os.environ.get('VEDIT_DIR', '/tmp/vedit')
W, H, FPS = 1080, 1920, 30
EDL = json.load(open(f'{S}/edl.json'))            # source ranges kept
SPEECH = sum(b - a for a, b in EDL)                # output length of speech part
DUR = 89.2
N = int(round(DUR * FPS))
LAY = f'{S}/work/layers'
OUT = f'{S}/work/final.mp4'

def eo(x): x = min(max(x, 0), 1); return 1 - (1 - x) ** 3

def src_time(t):
    o = 0
    for a, b in EDL:
        if t < o + (b - a): return a + (t - o)
        o += b - a
    return EDL[-1][1]

# --- B-roll: (out start, out end, file, in-point)
BROLL = [(8.0, 10.0, 'IMG_5144', 0.0), (17.65, 20.15, 'IMG_5150', 0.0), (20.15, 22.25, 'IMG_5141', 0.0),
         (45.74, 49.4, 'IMG_5160', 0.0), (60.62, 64.0, 'IMG_5153', 1.0), (71.62, 77.5, 'IMG_6271', 2.0)]
GRADE = None
def read_frames(path, ss, dur):
    cmd = ['ffmpeg', '-v', 'error', '-ss', str(ss), '-i', path, '-t', str(dur),
           '-vf', f'zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,fps={FPS},scale={W}:{H}:flags=lanczos', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    return np.frombuffer(subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout, np.uint8).reshape(-1, H, W, 3)
broll = {f: read_frames(f'{S}/src/{f}.MOV', ip, e - s + 0.15) for s, e, f, ip in BROLL}

# --- zoom: intro push + slams on big text
SLAMS = [(0.0, 3.3), (25.72, 28.0), (44.12, 45.72), (80.36, 82.75)]
def zoom_at(t):
    z = 1.15
    for a, b in SLAMS:
        if a <= t < b + 0.3:
            z += (0.12 * eo((t - a) / 0.12) + 0.03 * min(1, (t - a) / (b - a))) * (1 - eo((t - b) / 0.3))
    return z
TR = np.load(f'{S}/track.npy')
def gaussian_filter1d(x, sg):
    k = np.exp(-0.5 * (np.arange(-3 * sg, 3 * sg + 1) / sg) ** 2); k /= k.sum()
    return np.convolve(np.pad(x, 3 * sg, mode='edge'), k, 'valid')
TR_CX = gaussian_filter1d(TR[:, 0], 14); TR_HT = gaussian_filter1d(TR[:, 1], 8)
LAST = {'y0': 0, 'z': 1}
def zoom(img, z, cx=0.5, cy=0.45):
    w, h = W / z, H / z
    x0 = min(max(cx * W - w / 2, 0), W - w); y0 = min(max(cy * H - h / 2, 0), H - h)
    LAST['y0'] = y0; LAST['z'] = z
    if z <= 1.0001: return img
    return cv2.warpAffine(img, np.float32([[z, 0, -x0 * z], [0, z, -y0 * z]]), (W, H), flags=cv2.INTER_LINEAR)

def load_rgba(layer, i):
    p = f'{LAY}/{layer}/{i:04d}.png'
    if not os.path.exists(p): return None
    return cv2.cvtColor(cv2.imread(p, cv2.IMREAD_UNCHANGED), cv2.COLOR_BGRA2RGBA).astype(np.float32) / 255
def over(base, rgba):
    a = rgba[..., 3:4]; return rgba[..., :3] * a + base * (1 - a)

seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
    base_options=BaseOptions(model_asset_path=f'{S}/assets/selfie_multiclass.tflite'),
    running_mode=vision.RunningMode.IMAGE, output_confidence_masks=True))
def person_mask(img):
    m = 1 - seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img))).confidence_masks[0].numpy_view()
    m = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)
    return cv2.GaussianBlur(np.clip((m - 0.25) / 0.5, 0, 1), (0, 0), 2.5)

MG = [(10.3, 14.62), (34.8, 41.6), (64.0, 71.62), (85.6, 89.2)]
CUTS = sorted({x for a, b in MG for x in (a, b)} | {s for s, e, f, ip in BROLL} | {e for s, e, f, ip in BROLL})
CUTS = [c for c in CUTS if c < 91]
def flash(t):
    v = 0
    for c in CUTS:
        d = t - c
        if 0 <= d < 0.2: v = max(v, 0.5 * (1 - d / 0.2))
    return v

# --- sequential base reader
class Reader:
    def __init__(self, path):
        self.p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
        self.idx = -1; self.frame = None
    def get(self, k):
        while self.idx < k:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3: break
            self.frame = np.frombuffer(buf, np.uint8).reshape(H, W, 3); self.idx += 1
        return self.frame
rd = Reader(f'{S}/src/main_1080.mp4')

enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                        '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
                        f'{S}/work/video_only.mp4'], stdin=subprocess.PIPE)
prev_m = None
for i in range(N):
    t = i / FPS
    src = None
    for s, e, f, ip in BROLL:
        if s <= t < e:
            fr = broll[f][min(int((t - s) * FPS), len(broll[f]) - 1)]
            src = zoom(fr, 1.0 + 0.08 * (t - s) / (e - s), 0.5, 0.5)
    sf = min(int(round(src_time(min(t, SPEECH - 0.04)) * FPS)), len(TR) - 1)
    base = rd.get(sf)
    if src is None: src = zoom(base, zoom_at(t), TR_CX[sf] / W, 0.45)
    head_y = (TR_HT[sf] - LAST['y0']) * LAST['z']
    out = src.astype(np.float32) / 255
    back = load_rgba('back', i)
    if back is not None:
        rows_ = np.nonzero(back[..., 3].max(1) > 0.05)[0]
        if len(rows_):
            dy = int(np.clip(head_y + 110 - rows_[-1], 150 - rows_[0], 700))
            back = np.roll(back, dy, axis=0)
            if dy > 0: back[:dy] = 0
            elif dy < 0: back[dy:] = 0
        m = person_mask(src)
        if prev_m is not None: m = 0.6 * m + 0.4 * prev_m
        prev_m = m
        out = over(out, back)
        out = src.astype(np.float32) / 255 * m[..., None] + out * (1 - m[..., None])
    else:
        prev_m = None
    front = load_rgba('front', i)
    if front is not None: out = over(out, front)
    fl = flash(t)
    if fl: out = out + (1 - out) * fl
    if t > DUR - 0.3: out = out * max(0, (DUR - t) / 0.3)
    enc.stdin.write((np.clip(out, 0, 1) * 255).astype(np.uint8).tobytes())
    if i % 300 == 0: print(f'frame {i}/{N}', flush=True)
enc.stdin.close(); enc.wait()

# --- audio: speech cut per EDL (48k stereo) + SFX
SR = 48000
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', f'{S}/src/main.MOV', '-vn', '-ac', '2', '-ar', str(SR),
                      '-f', 'f32le', '-'], stdout=subprocess.PIPE, check=True).stdout
speech_src = np.frombuffer(raw, np.float32).reshape(-1, 2)
parts = []
fade = int(0.015 * SR)
for a, b in EDL:
    seg_a = speech_src[int(a * SR):int(b * SR)].copy()
    ramp = np.linspace(0, 1, fade)[:, None]
    seg_a[:fade] *= ramp; seg_a[-fade:] *= ramp[::-1]
    parts.append(seg_a)
speech = np.concatenate(parts)
mix = np.zeros((int(DUR * SR) + SR, 2), np.float32)
mix[:len(speech)] += speech
rng = np.random.default_rng(1)
def add(sig, t, g):
    a = int(t * SR); n = min(len(sig), len(mix) - a); mix[a:a + n] += (sig[:n] * g)[:, None]
def whoosh(d=0.45):
    n = int(d * SR); x = np.cumsum(rng.standard_normal(n)).astype(np.float32)
    x -= np.convolve(x, np.ones(64) / 64, 'same')
    return x / np.abs(x).max() * np.sin(np.linspace(0, np.pi, n)) ** 2
def boom(d=0.5):
    tt = np.arange(int(d * SR)) / SR
    return (np.sin(2 * np.pi * (70 - 30 * tt / d) * tt) * np.exp(-tt * 9)).astype(np.float32)
def tick(f=1600, d=0.06):
    tt = np.arange(int(d * SR)) / SR
    return (np.sin(2 * np.pi * f * tt) * np.exp(-tt * 70)).astype(np.float32)
def pop(d=0.09):
    tt = np.arange(int(d * SR)) / SR
    return (np.sin(2 * np.pi * (900 + 1400 * tt / d) * tt) * np.exp(-tt * 45)).astype(np.float32)
for c in CUTS: add(whoosh(), c - 0.22, 0.2)
for c in [a + 0.02 for a, b in SLAMS] + [12.98, 38.48, 68.6, 85.9]: add(boom(), c, 0.55)
for c in [3.3, 4.5]: add(pop(), c, 0.25)
for c in [0.82, 2.8, 20.4, 21.9, 32.1, 33.1, 33.8, 36.02, 38.48, 39.64, 53.64, 55.76, 59.04, 66.62, 68.6, 70.54,
          86.2, 86.5, 86.8, 13.6]:
    add(tick(), c, 0.16)
mix = np.clip(mix, -1, 1)
mix[int((DUR - 0.3) * SR):] *= np.linspace(1, 0, len(mix) - int((DUR - 0.3) * SR))[:, None]
with wave.open(f'{S}/work/audio.wav', 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f'{S}/work/video_only.mp4', '-i', f'{S}/work/audio.wav',
                '-af', 'highpass=f=70,acompressor=threshold=-18dB:ratio=2.5:makeup=2.5,alimiter=limit=0.95',
                '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest',
                '-movflags', '+faststart', OUT], check=True)
print('done', OUT)
