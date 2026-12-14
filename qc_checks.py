"""QC-проверки EXR прямо в плеере — то же, что обычно смотрят в Nuke (overbrights, negatives, NaN/Inf, clamps,
alpha, grain, hi-pass) плюс сводный лист 3×3. Всё считается по исходным float-данным кадра, до перевода
в цвет экрана, в потоках загрузчика: проигрывание с QC работает как обычное."""
import numpy as np
import cv2
from PySide6 import QtCore, QtGui

MODES = [  # (ключ, название в меню / на плашке) — в порядке студийного списка проверок
    ("over", "Overbrights"),
    ("neg", "Negatives"),
    ("grain", "Grain"),
    ("nan", "NaN / Inf"),
    ("alpha", "Alpha"),
    ("clamp", "Clamps"),
    ("hipass", "Hi-Pass"),
    ("blacks", "Black levels"),
    ("layers", "EXR layers"),
    ("sheet", "All checks"),
]
NAMES = dict(MODES)
HELP = {  # критерии студийного QC — подсказки в меню
    "over": "Extremely high values: pixels above the threshold (50 by default) are green",
    "neg": "Negative values: pixels below 0 in any channel are green",
    "grain": "Studio grain node: image + (image − blur 1) × 700, black clamp, saturation 2.25.\n"
             "Denoised or flat areas stand out; R / G / B in the channel list shows one channel.\n"
             "With a plate loaded (Difference with plate) — split against the plate's grain",
    "nan": "Infinite and NaN values: green checkers",
    "alpha": "Studio alpha node: the EXR alpha in green on black (no clamp). Unwanted baked masks,\n"
             "or a missing alpha the comp needs (all black). NaN in alpha shows white",
    "clamp": "Clamped pixels — R, G and B exactly equal — are green",
    "hipass": "Blurred image subtracted from the original: boiling areas of the render and forgotten masks",
    "blacks": "Exposure +4: crushed blacks, black level of the plate and CG",
    "layers": "All EXR layers side by side (like LayerContactSheet): masks left in the hires",
    "sheet": "All checks on one 3×3 sheet",
}
THRESHOLDS = (1.0, 10.0, 50.0, 100.0)  # порог пересвета
DEFAULT_THR = 50.0

GREEN = (70, 255, 70)  # подсветка, как в студийных нодах Nuke


def _pct(n, total):
    if not n:
        return "0"
    p = 100.0 * n / max(1, total)
    return f"{p:.2g}%" if p >= 0.01 else "<0.01%"


def _px(n):
    return f"{n:,}".replace(",", " ") + " px"


class Frame:
    """Кадр, разобранный для проверок: rgb без NaN, альфа, маска битых пикселей и картинка для экрана.
    Тяжёлое — через OpenCV (многопоточно), чтобы 4K-кадр с проверкой стоил чуть дороже обычного."""

    def __init__(self, a, params, linear, to_u8):
        if a.ndim == 2:
            a = a[:, :, None]
        self.is_float = a.dtype.kind == "f"
        f = a if a.dtype == np.float32 else a.astype(np.float32)
        if a.dtype == np.uint8:
            f *= 1 / 255.0
        elif a.dtype == np.uint16:
            f *= 1 / 65535.0
        c = f.shape[2]
        if c == 4:
            rgb = cv2.cvtColor(f, cv2.COLOR_RGBA2RGB)
            self.alpha_raw = np.ascontiguousarray(f[:, :, 3])
        elif c >= 3:
            rgb, self.alpha_raw = np.ascontiguousarray(f[:, :, :3]), None
        else:
            rgb, self.alpha_raw = cv2.merge([np.ascontiguousarray(f[:, :, 0])] * 3), None
        self.bad = None
        if self.is_float:  # NaN и ±Inf «заражают» сумму каналов — одна проверка на пиксель
            s = cv2.transform(f if c in (3, 4) else rgb, np.ones((1, c if c in (3, 4) else 3), np.float32))
            self.bad = ~np.isfinite(s)
            if self.bad.any():
                rgb = rgb.copy()
                rgb[self.bad] = 0.0
            else:
                self.bad = np.zeros(rgb.shape[:2], bool)
        self.rgb = rgb
        self.params, self.linear, self.to_u8 = params, linear, to_u8
        self.h, self.w = rgb.shape[:2]
        self._base = self._split = None

    def planes(self):
        if self._split is None:
            self._split = cv2.split(self.rgb)
        return self._split

    def cmax(self):
        r, g, b = self.planes()
        return cv2.max(cv2.max(r, g), b)

    def cmin(self):
        r, g, b = self.planes()
        return cv2.min(cv2.min(r, g), b)

    def display(self, ev=0.0):
        """Картинка для экрана (тот же вид и экспозиция, что без QC), uint8 RGB."""
        if ev == 0.0 and self._base is not None:
            return self._base
        e, _, view = self.params[:3]
        out, _ = self.to_u8(self.rgb, (e + ev, "RGB", view, False), self.linear)
        if ev == 0.0:
            self._base = out
        return out

    def dim(self):
        """Притушенный серый кадр — фон, на котором видно подсветку (яркость примерно как на экране)."""
        lum = cv2.transform(self.rgb, np.array([[0.2126, 0.7152, 0.0722]], np.float32))
        k = 2.0 ** self.params[0]
        if self.is_float and self.linear:
            lum = cv2.sqrt(cv2.max(lum * k, 0.0))
        elif k != 1.0:
            lum = lum * k
        g = cv2.convertScaleAbs(cv2.min(lum, 1.0), alpha=255 * 0.33)
        return cv2.cvtColor(g, cv2.COLOR_GRAY2RGB)

    def dot(self, mask):
        """Одиночные пиксели на экране не видны — раздуваем маску под размер кадра."""
        r = max(1, round(max(self.w, self.h) / 1400))
        k = np.ones((2 * r + 1, 2 * r + 1), np.uint8)
        return cv2.dilate(mask.view(np.uint8), k) > 0


def _ramp(t, c0, c1):
    t = np.clip(t, 0, 1)[:, None]
    return (np.array(c0, np.float32) * (1 - t) + np.array(c1, np.float32) * t).astype(np.uint8)


def chk_over(fr, thr):
    m = fr.cmax()
    mask = m > thr
    out = fr.dim()
    n = cv2.countNonZero(mask.view(np.uint8))
    if n:
        out[fr.dot(mask)] = GREEN
    mx = cv2.minMaxLoc(m)[1] if m.size else 0.0
    return out, f"over {thr:g}: {_pct(n, m.size)}  ·  max {mx:.3g}", n > 0


def chk_neg(fr, thr):
    m = fr.cmin()
    mask = m < 0
    out = fr.dim()
    n = cv2.countNonZero(mask.view(np.uint8))
    if n:
        out[fr.dot(mask)] = GREEN
    mn = cv2.minMaxLoc(m)[0] if m.size else 0.0
    return out, f"below 0: {_pct(n, m.size)}  ·  min {mn:.3g}", n > 0


def chk_nan(fr, thr):
    out = fr.dim()
    if fr.bad is None:
        return out, "not a float image", False
    n = cv2.countNonZero(fr.bad.view(np.uint8))
    if n:  # зелёные шашечки
        r = max(1, round(max(fr.w, fr.h) / 1400))
        m = cv2.dilate(fr.bad.view(np.uint8), np.ones((4 * r + 1, 4 * r + 1), np.uint8)) > 0
        yy, xx = np.nonzero(m)
        chk = (yy // (r + 1) + xx // (r + 1)) % 2 == 0
        out[yy[chk], xx[chk]] = GREEN
        out[yy[~chk], xx[~chk]] = (0, 0, 0)
    return out, (_px(n) if n else "none"), n > 0


def chk_clamp(fr, thr):
    """Склампленный пиксель — R, G и B в точности равны (как в студийной ноде: g == b, плюс r == g).
    В живом кадре с грейном каналы почти никогда не совпадают до бита."""
    r, g, b = fr.planes()
    m = (r == g) & (g == b)
    if fr.bad is not None:
        m &= ~fr.bad
    out = fr.dim()
    n = cv2.countNonZero(m.view(np.uint8))
    if n:
        out[m] = GREEN
    return out, f"R = G = B: {_pct(n, m.size)}", n > 0


def chk_alpha(fr, thr):
    if fr.alpha_raw is None:
        return np.zeros((fr.h, fr.w, 3), np.uint8), "no alpha channel", False
    al = fr.alpha_raw
    fin = np.isfinite(al)
    a = al if fin.all() else np.where(fin, al, 0.0).astype(np.float32)
    # Студийный Alpha-нод из Nuke: Shuffle alpha → rgba, Grade gain (0, 1, 0) — альфа зелёным на чёрном,
    # без клампа (больше 1 — ярче), через тот же вид и экспозицию, что у кадра.
    z = np.zeros_like(a)
    out, _ = fr.to_u8(cv2.merge([z, a, z]), (fr.params[0], "RGB", fr.params[2], False), fr.linear)
    bad = fin & ((a < -1e-4) | (a > 1 + 1e-4))
    nb, nn = cv2.countNonZero(bad.view(np.uint8)), int(fin.size - cv2.countNonZero(fin.view(np.uint8)))
    if nn:  # NaN в альфе — белым, чтобы не терялся на зелёном
        out[fr.dot(~fin)] = (255, 255, 255)
    solid = cv2.countNonZero((a > 0.998).view(np.uint8))
    semi = cv2.countNonZero(((a > 0.002) & (a < 0.998)).view(np.uint8))
    txt = "alpha present" + ("" if solid == a.size else f"  ·  not solid: {_pct(a.size - solid, a.size)}")
    if semi:
        txt += f"  ·  semi {_pct(semi, a.size)}"
    if nb:
        txt += f"  ·  out of 0–1: {_px(nb)}"
    if nn:
        txt += f"  ·  NaN: {_px(nn)}"
    return out, txt, bool(nb or nn)


# Студийный Grain-нод из Nuke:
#   Blur3 (gaussian, size 1) → Merge37 from: hires − blur  (высокие частоты = зерно)
#   Grade20 gain 140, black clamp → Grade1 multiply 5      (×700, отрицательное отсекается)
#   Saturation3 2.25, Rec 709                              (цвет зерна по каналам)
#   Merge38 plus: hires + усиленное зерно                 (поверх исходника, через тот же вид)
GRAIN_SIGMA = 1.0 / 2.3548  # Blur size 1 в Nuke — ширина гаусса на полувысоте (FWHM) = 1 px
GRAIN_GAIN = 140.0 * 5.0
GRAIN_SAT = 2.25
_REC709 = np.array([[0.2126, 0.7152, 0.0722]], np.float32)


def grain_boost(rgb):
    """Усиленное зерно как в Nuke-ноде (без исходника): float RGB → float RGB."""
    hp = cv2.subtract(rgb, cv2.GaussianBlur(rgb, (0, 0), GRAIN_SIGMA))
    g = cv2.max(hp * GRAIN_GAIN, 0.0)  # black clamp
    lum = cv2.cvtColor(cv2.transform(g, _REC709), cv2.COLOR_GRAY2RGB)
    return cv2.addWeighted(g, GRAIN_SAT, lum, 1.0 - GRAIN_SAT, 0.0), hp


def chk_grain(fr, thr):
    """Зерно как в студийном ноде Nuke: hires + (hires − blur 1) × 700, black clamp, saturation 2.25."""
    g, hp = grain_boost(fr.rgb)
    out, _ = fr.to_u8(cv2.add(fr.rgb, g), (fr.params[0], "RGB", fr.params[2], False), fr.linear)
    sd = [m * 1.2533 * 1000 for m in cv2.mean(np.abs(hp))[:3]]
    ch = {"R": 0, "G": 1, "B": 2}.get(fr.params[1])
    if ch is not None:  # R / G / B в списке каналов внизу — один канал серым
        out = cv2.cvtColor(np.ascontiguousarray(out[:, :, ch]), cv2.COLOR_GRAY2RGB)
        return out, f"{fr.params[1]}  ·  grain level {sd[ch]:.2f}", False
    return out, f"grain level R {sd[0]:.2f}  G {sd[1]:.2f}  B {sd[2]:.2f}", False


def chk_hipass(fr, thr):
    """Мелкие детали и края (как HighPass с Blur 8): видно швы, заплатки, следы ретуши."""
    d = fr.display()
    return cv2.convertScaleAbs(cv2.absdiff(d, cv2.GaussianBlur(d, (0, 0), 4.0)), alpha=6.0), "detail / edges", False


def chk_blacks(fr, thr):
    """+4 стопа: видно, не задавлены ли чёрные и одинаковы ли они у плейта и CG."""
    return fr.display(4.0), "exposure +4 — black levels", False


def chk_rgb(fr, thr):
    return fr.display(), "", False


CHECKS = {"over": chk_over, "neg": chk_neg, "nan": chk_nan, "clamp": chk_clamp, "alpha": chk_alpha,
          "grain": chk_grain, "hipass": chk_hipass, "blacks": chk_blacks}
SHEET = [("rgb", "RGB"), ("over", "OVERBRIGHTS"), ("neg", "NEGATIVES"), ("grain", "GRAIN"), ("nan", "NAN / INF"),
         ("alpha", "ALPHA"), ("clamp", "CLAMPS"), ("hipass", "HI-PASS"), ("blacks", "BLACKS +4")]


def _qimage(out):
    out = np.ascontiguousarray(out)
    h, w = out.shape[:2]
    return QtGui.QImage(out.data, w, h, out.strides[0], QtGui.QImage.Format_RGB888).copy()


def _sheet(a, params, linear, to_u8, thr):
    """Сводный лист 3×3 того же размера, что кадр (рисунки и комментарии остаются на своих местах).
    Цифры — по полному кадру, картинки — по уменьшенному."""
    h, w = a.shape[:2]
    tw, th = max(1, w // 3), max(1, h // 3)
    small = cv2.resize(a, (tw, th), interpolation=cv2.INTER_NEAREST)
    full = Frame(a, params, linear, to_u8)
    fr = Frame(small, params, linear, to_u8)
    canvas = np.zeros((h, w, 3), np.uint8)
    for k, (key, _) in enumerate(SHEET):
        tile, _, _ = (chk_rgb if key == "rgb" else CHECKS[key])(fr, thr)
        y, x = (k // 3) * th, (k % 3) * tw
        canvas[y:y + th, x:x + tw] = tile
    img = _qimage(canvas)
    p = QtGui.QPainter(img)
    f = QtGui.QFont()
    f.setPixelSize(max(10, th // 14))
    f.setBold(True)
    p.setFont(f)
    fm = QtGui.QFontMetrics(f)
    pad = max(3, th // 60)
    for k, (key, label) in enumerate(SHEET):
        x, y = (k % 3) * tw + pad * 2, (k // 3) * th + pad * 2
        r = QtCore.QRectF(x, y, fm.horizontalAdvance(label) + 2 * pad, fm.height() + pad)
        p.fillRect(r, QtGui.QColor(200, 200, 200, 225))
        p.setPen(QtGui.QColor(10, 10, 10))
        p.drawText(r, QtCore.Qt.AlignCenter, label)
    p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), max(1, pad // 2)))
    for k in (1, 2):
        p.drawLine(k * tw, 0, k * tw, h)
        p.drawLine(0, k * th, w, k * th)
    p.end()
    parts = []
    n = cv2.countNonZero((full.cmax() > thr).view(np.uint8))
    if n:
        parts.append(f"over {_pct(n, full.rgb[:, :, 0].size)}")
    n = cv2.countNonZero((full.cmin() < 0).view(np.uint8))
    if n:
        parts.append(f"neg {_pct(n, full.rgb[:, :, 0].size)}")
    if full.bad is not None and full.bad.any():
        parts.append(f"NaN {_px(cv2.countNonZero(full.bad.view(np.uint8)))}")
    img.setText("qc", "All checks  ·  " + ("  ·  ".join(parts) if parts else "no over / neg / NaN"))
    if parts:
        img.setText("qc_warn", "1")
    return img


def _label(p, x, y, label, size):
    f = QtGui.QFont()
    f.setPixelSize(size)
    f.setBold(True)
    p.setFont(f)
    fm = QtGui.QFontMetrics(f)
    pad = max(3, size // 4)
    r = QtCore.QRectF(x, y, fm.horizontalAdvance(label) + 2 * pad, fm.height() + pad)
    p.fillRect(r, QtGui.QColor(200, 200, 200, 225))
    p.setPen(QtGui.QColor(10, 10, 10))
    p.drawText(r, QtCore.Qt.AlignCenter, label)


def layers_sheet(layers, w, h, params, linear, to_u8):
    """LayerContactSheet: все слои EXR сеткой на кадре того же размера. layers = [(имя, numpy)]."""
    if params[3]:
        w, h = max(1, w // 2), max(1, h // 2)
    n = max(1, len(layers))
    cols = int(np.ceil(np.sqrt(n)))
    rows = int(np.ceil(n / cols))
    tw, th = max(1, w // cols), max(1, h // rows)
    canvas = np.zeros((h, w, 3), np.uint8)
    p0 = (params[0], "RGB", params[2], False)
    for k, (_, a) in enumerate(layers):
        if a.dtype.kind == "f":
            a = np.nan_to_num(a, nan=0.0, posinf=1e6, neginf=-1e6)
        small = cv2.resize(a, (tw, th), interpolation=cv2.INTER_AREA)
        if small.ndim == 2:
            small = small[:, :, None]
        if small.shape[2] < 3:
            small = np.repeat(small[:, :, :1], 3, axis=2)
        out, _ = to_u8(np.ascontiguousarray(small[:, :, :3]), p0, linear)
        y, x = (k // cols) * th, (k % cols) * tw
        canvas[y:y + th, x:x + tw] = out if out.ndim == 3 else out[:, :, None]
    img = _qimage(canvas)
    p = QtGui.QPainter(img)
    size = max(10, th // 14)
    for k, (name, _) in enumerate(layers):
        _label(p, (k % cols) * tw + 6, (k // cols) * th + 6, name, size)
    p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 2))
    for c in range(1, cols):
        p.drawLine(c * tw, 0, c * tw, h)
    for r in range(1, rows):
        p.drawLine(0, r * th, w, r * th)
    p.end()
    names = [nm for nm, _ in layers]
    img.setText("qc", f"EXR layers  ·  {len(names)}" + (": " + ", ".join(names) if len(names) <= 8 else ""))
    return img


def render(a, qc, params, linear, to_u8):
    """QImage кадра в режиме проверки. qc = (режим, порог пересвета)."""
    mode, thr = qc
    if params[3]:  # ½ res — уменьшаем без смешивания пикселей: NaN и негативы не размываются
        h, w = a.shape[:2]
        a = cv2.resize(a, (max(1, w // 2), max(1, h // 2)), interpolation=cv2.INTER_NEAREST)
        params = (params[0], params[1], params[2], False) + tuple(params[4:])
    if mode == "sheet":
        return _sheet(a, params, linear, to_u8, thr)
    fr = Frame(a, params, linear, to_u8)
    out, txt, warn = CHECKS[mode](fr, thr)
    img = _qimage(out)
    img.setText("qc", f"{NAMES[mode]}  ·  {txt}" if txt else NAMES[mode])
    if warn:
        img.setText("qc_warn", "1")
    return img
