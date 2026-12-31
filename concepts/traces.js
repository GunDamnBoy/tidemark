function drawTraces(sc) {
  const { c, W, H, w, h, S, m, fund, wave, shore, fill, buf, mix, text, targetLabel, data } = sc;
  const history = data.funding.history;
  const scale = m ? W / 740 : W / 1440;
  const surf = (0.45 + 0.67 * wave) * scale;
  const levelScale = m ? 63 : 105;
  const coast = (t) =>
    m
      ? H *
        (0.29 + 0.066 * sin(t * 4.2 - 2.23) + 0.061 * t - 0.014 * sin(10 * t) + (levelScale / H) * fund)
      : H *
        (0.18 +
          0.36 * smooth(0.03, 0.9, t) +
          0.042 * sin(t * 10.8 + 1) +
          0.023 * sin(t * 16.4 - 0.8) +
          (levelScale / H) * fund);
  const shoreY = (t) =>
    coast(t) + surf * (18 * noise(t * 9, 44) + 6 * noise(t * 21, 8) + 2.5 * noise(t * 60, 21));
  const roughness = (x, y) => fb(x * 0.011, y * 0.012, 5) * 26 + noise(x * 0.075, y * 0.09) * 3.2;
  // 水面的法線決定日照、天空反光與碎浪。水深用離最新潮痕的距離表示。
  function height(x, y) {
    return (
      fb(0.014 * x, 0.035 * y, 4) * 0.8 +
      fb(0.056 * x, 0.14 * y, 3) * 0.15 +
      0.2 * sin(0.04 * x - 0.078 * y + 3 * noise(x * 0.02, y * 0.02))
    );
  }
  const foot = Float64Array.from({ length: w }, (_, i) => shoreY(i / w));
  fill((p, u, v, s, q) => {
    const x = (u * W) / scale,
      y = (v * H) / scale;
    const d = (v * H - foot[floor(u * w + 0.00001)]) / surf;
    const k = d + roughness(x, y);
    if (k > 0) {
      const wet = exp(-k * 0.016),
        wet2 = exp(-k * 0.006);
      const streak = noise(x * 0.26, y * 0.04) * 0.5 + noise(x * 0.12, y * 0.02);
      const speck = random() < 0.008 ? random() * 42 : 0;
      const sand = streak * 1.9 + 1.8 * noise(x * 0.33, y * 0.61) - speck;
      buf[p] += sand - wet * 45 - wet2 * 8;
      buf[p + 1] += sand - wet * 40 - wet2 * 8;
      buf[p + 2] += sand - wet * 31 - wet2 * 6;
      if (k < 14) mix(p, 101, 68, 43, 0.57 * exp(-k * 0.36));
      if (k > 5) return;
    }
    const eddy = fb(0.008 * x, 0.011 * y, 4);
    const deep = smooth(-2, -(m ? 232 : 330), k + eddy * 70);
    const turquoise = exp(-abs(k) * 0.015);
    const ref = height(x, y);
    const dx = (height(x + 1, y) - ref) * 19;
    const dy = (height(x, y + 1) - ref) * 17;
    const sun = 1 / (1 + pow((u - 0.61) / 0.135, 2));
    const spec = exp(-11 * ((dx + 0.17) ** 2 + (dy + 0.52) ** 2)) * (0.22 + 0.95 * sun);
    const shimmer = exp(-2 * ((dx + 0.06) ** 2 + (dy + 0.41) ** 2));
    const grain = (random() - 0.5) * 6;
    const val = eddy * 32 + q * 22 + ref * 19 + dy * 9 + grain + shimmer * (9 + sun * 42);
    const z = smooth(0, m ? 0.18 : 0.26, v);
    const base = 1 - deep;
    if (k <= 0) {
      buf[p] = 12 + base * 15 + turquoise * 61 + val * 0.81;
      buf[p + 1] = 53 + base * 63 + turquoise * 48 + val;
      buf[p + 2] = 62 + base * 60 + turquoise * 38 + val;
      mix(p, 255, 255, 245, clamp(spec * 1.45));
      mix(p, 10, 48, 57, 0.69 * (1 - z));
    }
    if (k < -236) return;
    // 多尺度的浪花，水線愈近，泡沫愈密。
    const turbulence = fb(0.032 * x + eddy, 0.035 * y + eddy, 5);
    const rind = fb(x * 0.125 + turbulence * 2, y * 0.155 + turbulence * 2, 4);
    const splatter = fb(x * 0.51, y * 0.53, 2);
    const breaker = k + 74 + eddy * 60 + turbulence * 16;
    const froth =
      0.96 * exp(-abs(k) * 0.074) +
      0.97 * exp(-abs(breaker) * 0.056) +
      0.3 * exp(-abs(breaker + 27) * 0.017);
    const lace = 1 - abs(rind + 0.18 * sin(0.3 * k));
    const foam = clamp(
      (froth - 0.49 + (0.47 * turbulence + 0.24 * rind + 0.13 * splatter) + 0.55 * (lace - 0.71)) * 2.3,
    );
    const a =
      (0.21 * exp(-abs(breaker) * 0.026) + foam * 0.9 + exp(-abs(k) * 0.48)) * smooth(5, -1.5, k);
    const white = 243 + grain + splatter * 12;
    mix(p, white, white + 5, white + 1, clamp(a) * (0.45 + 0.55 * z));
  });
  const N = history.length;
  const t0 = history.at(-1).month;
  const monthIndex = (s) => {
    const [y, m] = s.split("-").map(Number);
    return y * 12 + m;
  };
  const months = monthIndex(data.exports.target) - monthIndex(t0);
  const cover = c.createLinearGradient(0, 0, 0, m ? 164 : 148);
  cover.addColorStop(0, "rgba(8,43,52,.68)");
  cover.addColorStop(0.55, "rgba(10,46,53,.64)");
  cover.addColorStop(1, "rgba(10,46,53,0)");
  c.fillStyle = cover;
  c.fillRect(0, 0, W, m ? 164 : 148);
  const gap = m ? 8.5 : 12.5;
  function track(t, n) {
    const { total } = history[n];
    const age = (N - 1 - n) / (N - 1);
    // 所有月份共用水位比例尺。月份只影響線的深淺與潮痕的細部紋理。
    const delta = total - fund;
    return (
      coast(t) +
      levelScale * delta +
      surf *
        (16 * noise(9 * t, 44 + age * 0.6) +
          4 * noise(21 * t, 8 + age) +
          2 * noise(72 * t, 20 + age) +
          1 * noise(130 * t, n))
    );
  }
  const highWater = max(...history.map((d) => d.total));
  const edge = (t) =>
    coast(t) +
    levelScale * (highWater - fund) +
    (m ? 54 : 78) +
    28 * shore +
    surf * (12 * noise(t * 9, 44) + 3 * noise(t * 21, 8));
  const ahead = (t, n) => edge(t) + (n - months) * gap + surf * noise(t * 28, n + 40);

  const opacity = m ? [0.58, 0.74, 0.84, 0.68] : [0.45, 0.58, 0.88, 0.75];
  function ink(col, a) {
    const g = c.createLinearGradient(0, 0, W, 0);
    [0, 0.25, 0.54, 1].forEach((t, i) => g.addColorStop(t, "rgba(" + col + "," + a * opacity[i] + ")"));
    return g;
  }
  for (let n = 0; n < N - 1; n++) {
    const k = n / (N - 1);
    path(c, rounds(), (t) => [t * W, track(t, n)]);
    c.save();
    c.translate(0, m ? 1 : 1.5);
    c.lineWidth = m ? 0.85 : 1.3;
    c.strokeStyle = ink("255,250,226", 0.75);
    c.stroke();
    c.restore();
    c.lineWidth = m ? 0.58 : 0.98;
    c.strokeStyle = ink("87,58,34", 0.56 + 0.43 * k);
    c.stroke();
  }
  function rounds() {
    return Math.ceil(W * S);
  }
  c.save();
  c.setLineDash(m ? [4, 4] : [8, 7]);
  for (let i = 1; i <= months; i++) {
    path(c, rounds(), (t) => [t * W, ahead(t, i)]);
    c.lineWidth = i === months ? 1.45 : 0.95;
    c.strokeStyle = ink(i === months ? "151,51,24" : "112,79,53", i === months ? 1 : 0.8);
    c.stroke();
  }
  c.restore();
  // 最新潮痕直接貼合浪花，用濕沙的深色勾勒。
  path(c, rounds(), (t) => {
    const x = (t * W) / scale;
    let y = shoreY(t);
    for (let i = 0; i < 3; i++) y = shoreY(t) + (3 - roughness(x, y / scale)) * surf;
    return [t * W, y];
  });
  c.strokeStyle = "rgba(83,50,24,.51)";
  c.lineWidth = m ? 0.85 : 1.25;
  c.stroke();
  // 最後一道水線的細小泡沫
  for (let i = 0; i < W * 6; i++) {
    const t = random(),
      x = t * W,
      y = shoreY(t) + (random() - 0.5) * 14 * surf;
    const k = (y - shoreY(t)) / surf + roughness(x / scale, y / scale);
    if (abs(k) < 5) disc(c, x, y, random() * 1.1 * scale, "rgba(255,251,238,.73)");
  }
  const ax = m ? 0.59 : 0.62;
  const x = ax * W,
    y = ahead(ax, months),
    ty = y + (m ? 26 : 37);
  line(c, "#8f391f", 1, x, y, x, ty);
  line(c, "#8f391f", 1, x, ty, x + (m ? -13 : 13), ty);
  disc(c, x, y, m ? 3.4 : 4.6, "#91381d");
  text(targetLabel, x + (m ? -19 : 19), ty, m ? "right" : "left", "#71351f");
}
