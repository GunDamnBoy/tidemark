// 靜態數值繪圖。所有紋理以固定種子計算，每次輸出相同。
const { sin, cos, pow, abs, exp, sqrt, floor, min, max, hypot, PI } = Math;
const clamp = (x) => min(1, max(0, x));
function smooth(a, b, v) {
  const t = clamp((v - a) / (b - a));
  return t * t * (3 - 2 * t);
}
const lerp = (a, b, t) => a + (b - a) * t;
function rng(seed) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}
const random = rng(91287);
const field = Float32Array.from({ length: 512 * 512 }, () => random() * 2 - 1);
function noise(x, y) {
  let i = floor(x),
    j = floor(y),
    a = x - i,
    b = y - j;
  a *= a * (3 - 2 * a);
  b *= b * (3 - 2 * b);
  const k = i & 511,
    l = (i + 1) & 511,
    m = (j & 511) * 512,
    n = ((j + 1) & 511) * 512;
  return lerp(lerp(field[k + m], field[l + m], a), lerp(field[k + n], field[l + n], a), b);
}
function fb(x, y, n = 5) {
  let t = 0,
    w = 0.54;
  for (let i = 0; i < n; i++) {
    t += noise(x, y) * w;
    w *= 0.53;
    const u = x * 1.77 + y * 1.03;
    y = y * 1.77 - x * 1.03;
    x = u;
  }
  return t;
}
function path(c, steps, f) {
  c.beginPath();
  for (let i = 0; i <= steps; i++) {
    const [x, y] = f(i / steps);
    if (i) c.lineTo(x, y);
    else c.moveTo(x, y);
  }
}
function line(c, color, width, x1, y1, x2, y2) {
  c.strokeStyle = color;
  c.lineWidth = width;
  c.beginPath();
  c.moveTo(x1, y1);
  c.lineTo(x2, y2);
  c.stroke();
}
function disc(c, x, y, r, color) {
  c.beginPath();
  c.arc(x, y, r, 0, PI * 2);
  c.fillStyle = color;
  c.fill();
}
function gradient(c, stops, ...xy) {
  const g = c.createLinearGradient(...xy);
  for (const [t, col] of stops) g.addColorStop(t, col);
  return g;
}
function makeScene(canvas, data, targetLabel) {
  const W = canvas.clientWidth,
    H = canvas.clientHeight,
    m = W <= 760;
  const S = m ? 2.5 : 1.6;
  const w = (canvas.width = Math.round(W * S)),
    h = (canvas.height = Math.round(H * S));
  const c = canvas.getContext("2d", { alpha: false });
  const pixels = c.createImageData(w, h),
    buf = pixels.data;
  c.scale(S, S);
  const fund = data.funding.total,
    parts = Object.entries(data.funding.parts);
  const wave = data.volatility["台股"].percentile / 100;
  const shore = data.exports.estimate / 100;
  const U = m ? W / 390 : W / 1440;
  function fill(shader) {
    let p = 0;
    for (let j = 0; j < h; j++)
      for (let i = 0; i < w; i++) {
        const x = i / w,
          y = j / h;
        const q = fb(5 * x + 3, 6 * y + 4, 4);
        const light = 9 * cos((x - 0.3) * 3.7) + 8 * sin(y * 5.4 - 0.4) + 8 * q;
        const grit = (random() + random() - 1) * 9 + 1.8 * noise(i * 0.29, j * 0.3);
        const s = light + grit;
        buf[p] = 231 + s;
        buf[p + 1] = 210 + s;
        buf[p + 2] = 176 + s;
        buf[p + 3] = 255;
        shader(p, x, y, s, q);
        p += 4;
      }
    c.putImageData(pixels, 0, 0);
  }
  function mix(p, r, g, b, a) {
    buf[p] = lerp(buf[p], r, a);
    buf[p + 1] = lerp(buf[p + 1], g, a);
    buf[p + 2] = lerp(buf[p + 2], b, a);
  }
  function text(label, x, y, align = "left", color = "#17323a") {
    c.fillStyle = color;
    c.textAlign = align;
    c.textBaseline = "middle";
    c.font = "500 " + (m ? 14 : 16) + 'px "Noto Sans TC"';
    c.fillText(label, x, y);
  }
  return {
    cpixels: pixels,
    c,
    W,
    H,
    w,
    h,
    U,
    S,
    m,
    fund,
    parts,
    wave,
    shore,
    fill,
    buf,
    mix,
    text,
    targetLabel,
    data,
  };
}
