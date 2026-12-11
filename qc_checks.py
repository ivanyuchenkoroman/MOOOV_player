"""QC-проверки EXR прямо в плеере — то же, что обычно смотрят в Nuke (overbrights, negatives, NaN/Inf, clamps,
alpha, grain, hi-pass) плюс сводный лист 3×3. Всё считается по исходным float-данным кадра, до перевода
в цвет экрана, в потоках загрузчика: проигрывание с QC работает как обычное."""
import numpy as np
import cv2
from PySide6 import QtCore, QtGui

MODES = [  # (ключ, название в меню / на плашке)
    ("over", "Overbrights"),
    ("neg", "Negatives"),
    ("nan", "NaN / Inf"),
    ("clamp", "Clamps"),
    ("alpha", "Alpha"),
    ("grain", "Grain"),
    ("hipass", "Hi-Pass"),
    ("blacks", "Black levels"),
    ("sheet", "All checks"),
]
NAMES = dict(MODES)
THRESHOLDS = (1.0, 2.0, 5.0, 10.0)  # порог пересвета

MAGENTA = np.array([255, 0, 255], np.uint8)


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
        stops = np.log2(m[mask] / thr) / 3.0  # жёлтый у порога → красный на 3 стопа выше
        out[mask] = _ramp(stops, (255, 225, 40), (255, 40, 40))
    mx = cv2.minMaxLoc(m)[1] if m.size else 0.0
    return out, f"over {thr:g}: {_pct(n, m.size)}  ·  max {mx:.3g}", n > 0


def chk_neg(fr, thr):
    m = fr.cmin()
    mask = m < 0
    out = fr.dim()
    n = cv2.countNonZero(mask.view(np.uint8))
    if n:
        out[fr.dot(mask)] = (40, 120, 255)
        out[mask] = _ramp(-m[mask] * 20, (90, 220, 255), (40, 80, 255))
    mn = cv2.minMaxLoc(m)[0] if m.size else 0.0
    return out, f"below 0: {_pct(n, m.size)}  ·  min {mn:.3g}", n > 0


def chk_nan(fr, thr):
    out = fr.dim()
    if fr.bad is None:
        return out, "not a float image", False
    n = cv2.countNonZero(fr.bad.view(np.uint8))
    if n:
        out[fr.dot(fr.bad)] = MAGENTA
    return out, (_px(n) if n else "none"), n > 0


def chk_clamp(fr, thr):
    """Срезанные значения: ровно 1.0 в любом канале (сверху) и чистый 0 во всех (снизу — нет даже зерна)."""
    hi = fr.cmax() >= 1.0 if not fr.is_float else None
    if hi is None:
        r, g, b = fr.planes()
        hi = (r == 1.0) | (g == 1.0) | (b == 1.0)
    lo = (fr.cmax() == 0.0) & (fr.cmin() == 0.0)
    out = fr.dim()
    out[lo] = (40, 90, 255)
    out[hi] = (255, 150, 30)
    nh, nl = cv2.countNonZero(hi.view(np.uint8)), cv2.countNonZero(lo.view(np.uint8))
    return out, f"= 1.0: {_pct(nh, hi.size)}  ·  pure 0: {_pct(nl, lo.size)}", False


def chk_alpha(fr, thr):
    if fr.alpha_raw is None:
        return np.zeros((fr.h, fr.w, 3), np.uint8), "no alpha channel", False
    al = fr.alpha_raw
    fin = np.isfinite(al)
    a = al if fin.all() else np.where(fin, al, 0.0).astype(np.float32)
    g = cv2.convertScaleAbs(cv2.min(cv2.max(a, 0.0), 1.0), alpha=255)
    out = cv2.cvtColor(g, cv2.COLOR_GRAY2RGB)
    bad = fin & ((a < -1e-4) | (a > 1 + 1e-4))
    nb, nn = cv2.countNonZero(bad.view(np.uint8)), int(fin.size - cv2.countNonZero(fin.view(np.uint8)))
    if nb:
        out[fr.dot(bad)] = (255, 60, 60)
    if nn:
        out[fr.dot(~fin)] = MAGENTA
    semi = cv2.countNonZero(((a > 0.002) & (a < 0.998)).view(np.uint8))
    txt = f"semi-transparent {_pct(semi, a.size)}"
    if nb:
        txt += f"  ·  out of 0–1: {_px(nb)}"
    if nn:
        txt += f"  ·  NaN: {_px(nn)}"
    return out, txt, bool(nb or nn)


def chk_grain(fr, thr):
    """Кадр минус размытый кадр, усиленно: зерно должно быть ровным по всему кадру."""
    d = fr.display()
    bl = cv2.GaussianBlur(d, (0, 0), 1.5)
    out = cv2.addWeighted(d, 8.0, bl, -8.0, 128.0)
    sd = sum(cv2.mean(cv2.absdiff(d, bl))[:3]) / 3 * 1.2533  # σ шума по среднему модулю
    return out, f"grain σ ≈ {sd:.2f} (8-bit)", False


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
SHEET = [("rgb", "RGB"), ("over", "OVERBRIGHTS"), ("neg", "NEGATIVES"), ("nan", "NAN / INF"), ("clamp", "CLAMPS"),
         ("alpha", "ALPHA"), ("grain", "GRAIN"), ("hipass", "HI-PASS"), ("blacks", "BLACKS +4")]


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
