// 正交投影。逐列從遠至近光柵化海面，保存最前端的剖面線。
function drawSea(sc, weights) {
  const { W, H, w, h, S, c, m, wave, fund, parts, shore, fill, buf, mix } = sc;
  const Y = m ? H / 1100 : H / 900;
  const unit = m ? W / 800 : W / 1440;
  const gaugeX = m ? 0.53 : 0.64;
  const average = (m ? (weights ? 352 : 287) : weights ? 306 : 265) * Y;
  const level = average - fund * Y * (m ? 193 : 217);
  const amp = (0.2 + 0.85 * wave) * Y;
  const depth = weights ? (m ? 337 : 370) * Y : (m ? 105 : 115) * Y;
  const horizon = level - depth * (weights ? 0.39 : 0.44);
  const balls = parts.map(([name, value], k) => {
    const x = (m ? [0.115, 0.306, 0.545, 0.795] : [0.295, 0.439, 0.593, 0.777])[k];
    const r = (12 + 68 * sqrt(abs(value))) * unit;
    const z = [0.373, 0.285, 0.575, 0.455][k];
    return { name, value, x, r, z };
  });
  const plane = (u, z) =>
    horizon + depth * z + (weights ? (48 * (u - 0.5) + 15 * sin(u * 4.5 - 1)) * Y : 0);
  const shoreH = (m ? 23 : 41) * Y * (1 + shore * 2);
  // 以三組不同尺度生成遠方山脊，岸的垂直尺度由出口估計決定。
  function ridges(t, layer) {
    const a = (m ? 0.68 : 0.74) - layer * 0.06;
    const ramp = smooth(a, 1.09, t);
    return (
      ramp *
      (0.86 +
        0.31 * sin(18 * t + layer * 3) +
        0.26 * cos(35 * t + layer * 4) +
        0.39 * fb(t * 27, layer + 6, 6)) *
      shoreH *
      (1.15 + layer * 0.19)
    );
  }
  const rim = Float32Array.from({ length: w }, (_, i) => plane(i / w, 0));
  fill((p, u, v, s, q) => {
    const y = v * H;
    const dist = rim[floor(u * w + 0.00001)] - y;
    const mist = exp(-abs(dist) / (96 * Y));
    mix(p, 255, 247, 224, mist * 0.55);
    if (dist < 0 || dist > 2 * shoreH || u < 0.42) return;
    for (let j = 2; j >= 0; j--) {
      const ht = ridges(u, j);
      const fog = dist / (ht + 0.01);
      if (dist < ht) {
        const rock = fb(u * 50 - dist * 0.012, dist * 0.062, 5) * 34 + 6 * random();
        const light =
          rock +
          8 * sin(u * 192 + noise(u * 41, j + 22) * 3 + dist * 0.04) +
          16 * fb(u * 144 - dist * 0.03, dist * 0.02, 3);
        const haze = 0.52 + 0.31 * smooth(0, 0.8, fog);
        mix(p, 119 + 31 * j + light, 94 + 32 * j + light, 68 + 31 * j + light, haze);
      }
    }
  });
  const sand = buf.slice();
  const front = new Float32Array(w);
  const base = (u, t) => plane(u, t);
  // 波峰偏斜。疊加短波、風紋與各項力量造成的局部位移。
  function elevation(x, z) {
    if (weights) {
      let r = 0;
      for (const a of balls) {
        const dx = ((x - a.x) * W) / unit,
          dz = ((z - a.z) * depth) / (unit * (m ? 0.65 : 0.52));
        const l = hypot(dx, dz),
          R = a.r / unit;
        const t = l / R;
        const strength = a.value;
        r +=
          strength *
          (64 * exp(-t * t * 0.7) -
            28 * exp(-((t - 1.19) ** 2) * 9) -
            14 * exp(-0.32 * t) * sin(8.7 * t - 2));
        if (dx > 0)
          r += 7 * strength * exp(-dz * dz * 0.000045) * sin(0.067 * dx - 2.1 * z) * smooth(1.2, 2.6, t);
      }
      const swell = sin(x * 27 + 3 * z) * 6 + sin(x * 15 - 8 * z) * 5 + sin(z * 24 + x * 17) * 3;
      return (
        (r * unit + amp * (swell * 0.56 + fb(x * 18, z * 7, 3) * 4 + fb(x * 60, z * 24, 2) * 0.6)) *
        smooth(0, 0.13, z)
      );
    }
    const f = m ? x * 0.7 + 0.15 : x;
    const breadth = sin(f * 12 + z * 3.1) * 12 + sin(f * 23 - 4.1 * z) * 8;
    const crest = cos(f * 15 - 1.2 * z - 0.28 + 1.4 * sin(z * 3.1) + 0.32 * noise(f * 8, z * 2));
    const swell = 57 * pow(0.5 + crest * 0.5, 4) - 15;
    const chop = fb(f * 19, z * 4, 4) * 15 + fb(f * 81, z * 16, 3) * 2;
    const hgt = swell + breadth + chop + 5 * cos(f * 49 + z * 13);
    return amp * hgt * smooth(0.0, 0.25, z) * (0.78 + 0.28 * z) * (0.65 + 0.62 * sin(PI * x) ** 2);
  }

  const cols = w,
    rows = Math.ceil(depth * S * 2.15);
  const prev = new Float32Array(w);
  const peak = new Float32Array(w);
  for (let n = 0; n <= rows; n++) {
    const z = n / rows;
    for (let i = 0; i < cols; i++) {
      const x = i / w;
      const e = elevation(x, z);
      peak[i] = e;
      front[i] = base(x, z) - e;
    }
    for (let i = 0; i < cols; i++) {
      const x = i / w;
      const y = front[i];
      const high = peak[i];
      const dx = (peak[min(i + 1, w - 1)] - peak[max(0, i - 1)]) * 0.5 * S;
      const dz = ((high - prev[i]) * rows) / depth;
      const shimmer = fb(x * (m ? 97 : 220), z * 105, 3);
      const grain = noise(x * W * 0.4, z * 172) * 0.05 + shimmer * (weights ? 0.21 : 0.31);
      const nx = -dx * (m ? 0.35 : 0.7) + grain * 0.55,
        nz = dz * (weights ? 0.59 : 0.44) + grain;
      const norm = 1 / sqrt(1 + nx * nx + nz * nz);
      const nDot = clamp((0.68 + 0.31 * nx + 0.59 * nz) * norm);
      const fresnel = pow(1 - clamp((0.28 + nz * 0.72) * norm), 3);
      const sun = exp(-((nx + 0.21) ** 2 + (nz + 0.44) ** 2) * 83);
      const glint = exp(-((nx + 0.1) ** 2 + (nz + 0.47) ** 2) * 10) * 0.42;
      const deep = (1 - fresnel) * 0.78 + 0.31 * (1 - nDot);
      const away = pow(1 - z, 9);
      let lum = (1 - deep) * 58 + shimmer * 12 + high * 0.32 + noise(x * 140, z * 180) * 4;
      let gl = glint * (0.45 + 0.6 * sin(PI * x) ** 2) + 1.15 * sun;
      // 物件在海面上的接觸遮蔽和倒影
      let refl = 0;
      if (weights) {
        for (const a of balls) {
          const q = ((x - a.x) * W) / a.r;
          const r = ((z - a.z) * depth) / a.r;
          const l = q * q + r * r * 3;
          lum -= 46 * exp(-l * 0.6);
          gl *= 1 - 0.86 * exp(-l * 0.62);
          if (r > 0) refl += exp(-((q + grain * 0.74) ** 2) * 1.9 - r * 0.77) * 0.8;
        }
      } else {
        const u = ((x - gaugeX) * W) / unit;
        if (z > 0.4) refl = exp(-((u + grain * 33) ** 2) / 1420) * 0.64;
      }
      const facets = n % 24 < 2 && weights ? 41 : 0;
      const light = lum + facets;
      const fleck = fb(154 * x, 92 * z, 3) + 0.35 * noise(x * 420, z * 209);
      const foam = clamp(
        (high / (weights ? unit : amp) - (weights ? 23 : 36)) * 0.031 +
          0.56 * shimmer +
          0.41 * fleck -
          0.12,
      );
      const sky = clamp(gl * 0.76 + foam * 0.82 + away * 0.4);
      const tint = clamp((high / amp + 12) / 66);
      let red = lerp(4 + light * 0.63, 255, sky);
      let green = lerp(49 + light * 1.6 + 20 * tint, 250, sky);
      let blue = lerp(58 + light * 1.55 + 16 * tint, 233, sky);
      if (refl > 0.01) {
        red = lerp(red, 200 + grain * 88, refl);
        green = lerp(green, 148 + grain * 87, refl);
        blue = lerp(blue, 87 + grain * 85, refl);
      }
      const start = n === 0 ? floor(y * S) : floor((base(x, (n - 1) / rows) - prev[i]) * S);
      const end = floor(y * S);
      const fade = weights ? smooth(1, 0.76, z) : 1;
      for (let j = min(start, end); j <= max(start, end); j++) {
        const p = (j * w + i) * 4;
        if (fade > 0.995) {
          buf[p] = red;
          buf[p + 1] = green;
          buf[p + 2] = blue;
        } else {
          buf[p] = lerp(sand[p], red, fade);
          buf[p + 1] = lerp(sand[p + 1], green, fade);
          buf[p + 2] = lerp(sand[p + 2], blue, fade);
        }
      }
      prev[i] = high;
    }
  }
  if (!weights) {
    // 透過波面進入水下的光束，最前緣以下是垂直剖面。
    for (let i = 0; i < w; i++) {
      const x = i / w,
        y = front[i],
        bottom = (m ? 636 : 747) * Y;
      const maxY = bottom;
      for (let j = floor(y * S); j < maxY * S; j++) {
        const d = (j / S - y) / Y;
        const v = j / S / maxY;
        const u = x + d * 0.00021;
        const shafts =
          fb(u * 63, d * 0.0011, 4) * 0.53 +
          noise(u * 120, d * 0.001) * 0.14 +
          noise(u * 18, d * 0.002) * 0.32;
        const ray = exp(-d * 0.014) * (1 + 0.87 * shafts);
        const foam = exp(-d * 0.19) * (0.4 + 0.43 * noise(x * 80, 44));
        const glaze = exp(-d * 0.032);
        const f = smooth(1, 0.68, v);
        const grain = (random() - 0.5) * 6;
        let bright = grain + ray * 30 + glaze * 37 + foam * 123 + shafts * 14;
        const p = (j * w + i) * 4;
        mix(p, 7 + bright * 0.65, 54 + bright + ray * 49, 62 + bright + ray * 42, f);
      }
    }
  }
  // 沙色前景留給標題與估計，濃淡只依投影位置計算。
  if (!m)
    for (let i = 0; i < w; i++) {
      const x = i / w;
      const edge = (weights ? 504 : 512) + smooth(0.36, 0.65, x) * 182;
      for (let j = floor((edge - 172) * Y * S); j < h; j++) {
        const p = (j * w + i) * 4;
        const t = smooth(edge - 172, edge, j / (S * Y));
        mix(p, sand[p], sand[p + 1], sand[p + 2], t);
      }
    }
  c.putImageData(sc.cpixels, 0, 0);
  if (weights) drawWeights(sc, balls, plane);
  else drawGauge(sc, gaugeX * W, average, level, unit, Y, front);
}

function drawGauge(sc, x, avg, water, unit, Y, front) {
  const { c, m, W, H, w, text } = sc;
  const r = (m ? 32 : 38) * unit,
    top = (m ? 159 : 111) * Y;
  const bottom = (m ? 608 : 666) * Y;

  const scaleStep = (m ? 11 : 12) * Y;
  const accent = "#96391e";
  // 氣泡沿水面散落。
  for (let j = 0; j < 4200; j++) {
    const tx = random(),
      ty = front[floor(w * tx)] + random() ** 2 * 130 * Y;
    if (ty > H * 0.47 && tx < 0.48 && !m) continue;
    const a = smooth(0.7, 0.49, ty / H) * random() * 0.54;
    disc(c, tx * W, ty, (0.2 + random() ** 4 * 1.55) * unit, "rgba(246,255,242," + a + ")");
  }
  function body(base) {
    c.save();
    c.translate(base, 0);
    c.fillStyle = gradient(
      c,
      [
        [0, "#332b1e"],
        [0.13, "#b68444"],
        [0.22, "#fff1c6"],
        [0.29, "#734720"],
        [0.83, "#b78445"],
        [1, "#3d291a"],
      ],
      -r,
      0,
      1.25 * r,
      0,
    );
    c.fillRect(-r, top, 2.26 * r, bottom - top);
    c.fillStyle = gradient(
      c,
      [
        [0, "#7e5939"],
        [0.6, "#4a3726"],
        [1, "#2b231c"],
      ],
      r,
      0,
      1.26 * r,
      0,
    );
    c.fillRect(r, top, 0.25 * r, bottom - top);
    c.fillStyle = gradient(
      c,
      [
        [0, "#cfae7b"],
        [0.08, "#fff5d7"],
        [0.81, "#f6dfb7"],
        [1, "#b5915d"],
      ],
      -r,
      0,
      r,
      0,
    );
    c.fillRect(-0.89 * r, top + 4 * Y, 1.8 * r, bottom - top);
    for (let t = -40; t <= 40; t++) {
      const y = avg + t * scaleStep;
      if (y < top + 29 * Y || y > bottom) continue;
      const len = t % 5 === 0 ? 1.08 : t % 2 === 0 ? 0.64 : 0.38;
      line(c, "#2a3634", unit * (t % 5 === 0 ? 3.7 : 2.2), -0.87 * r, y, (len - 0.87) * r, y);
      line(c, "#39403a", unit * 1.6, 0.64 * r, y, 0.89 * r, y);
    }
    for (let i = 0; i < 1800; i++) {
      c.fillStyle = "rgba(118,63,26,.08)";
      c.fillRect(
        (random() * 1.7 - 0.83) * r,
        top + (bottom - top) * random(),
        unit * random(),
        4 * random(),
      );
    }
    for (let t of [0, 1]) {
      const y = top + t * 8 * Y;
      c.fillStyle = gradient(
        c,
        [
          [0, "#5e3618"],
          [0.09, "#fff7cc"],
          [0.24, "#dfae66"],
          [0.55, "#a46a32"],
          [0.8, "#d39446"],
          [1, "#4e3018"],
        ],
        -r,
        0,
        r,
        0,
      );
      c.fillRect(-r * 1.06, y, r * 2.39, (t ? 2 : 8) * Y);
    }
    line(c, "#fce6ad", 1, -r, top, 1.3 * r, top);
    for (const dir of [-1, 1]) {
      disc(c, dir * r * 0.57, top + 21 * Y, r * 0.085, "#614525");
      disc(c, dir * r * 0.57, top + 20.5 * Y, r * 0.058, "#b38a59");
      disc(c, dir * r * 0.57 - 0.5, top + 20 * Y, r * 0.03, "#fff2c7");
    }
    c.fillStyle = "#1a343a";
    c.fillRect(-r, avg - 2 * Y, 2 * r, 4 * Y);
    c.restore();
  }
  // 水下部分經折射，輪廓偏移，隨深度消失。
  c.save();
  c.beginPath();
  c.rect(0, 0, W, water);
  c.clip();
  body(x);
  c.restore();
  for (let y = water; y < bottom; y += 2) {
    c.save();
    c.beginPath();
    c.rect(0, y, W, 2.1);
    c.clip();
    c.globalAlpha = 0.55 * smooth(bottom, water, y);
    body(x + unit * (3 * noise(10, y * 0.1) - 6));
    c.restore();
  }
  line(c, "#15333b", 1, x - 3 * r, avg, x - r, avg);
  text("平均水位", x - 3 * r - 9, avg, "right");
  c.fillStyle = accent;
  c.fillRect(x - r, water - 6 * Y, 2.28 * r, 6 * Y);
  line(c, "#fff9e3", 1.5, x - r * 1.35, water, x + r * 1.6, water);
  for (let j = 0; j < 460; j++) {
    const t = random() * 2 * PI;
    const rr = (1.25 + random() ** 3 * 1.4) * r;
    disc(
      c,
      x + rr * cos(t),
      water + rr * 0.2 * sin(t) - random() ** 7 * 14 * unit,
      (random() ** 2 * 2.2 + 0.25) * unit,
      "rgba(255,253,233," + random() * 0.85 + ")",
    );
  }
}
function drawWeights(sc, balls, plane) {
  const { c, W, H, m, text } = sc;
  // 黃銅球的亮部由球面法線、上方沙色天光與下方海面反射生成。
  for (const a of balls) {
    const r = a.r,
      x = a.x * W,
      y = plane(a.x, a.z) - r * 0.88 - a.value * r * 0.32;
    const labelY = m ? 146 + [4, -8, 23, 3][balls.indexOf(a)] : 145 + [15, -14, 35, 3][balls.indexOf(a)];
    const leaderY = labelY + 15;
    line(c, "#634c2d", m ? 0.85 : 1.2, x, leaderY, x, y - r * 0.86);
    line(c, "#fff2c6", 0.7, x + 1, leaderY, x + 1, y - r);
    text(a.name, x, labelY, "center");
    c.save();
    c.translate(x, y);
    c.fillStyle = gradient(
      c,
      [
        [0, "#643e22"],
        [0.29, "#edca88"],
        [0.38, "#ffebbc"],
        [0.7, "#ac692d"],
        [1, "#3e291c"],
      ],
      -r * 0.116,
      0,
      r * 0.116,
      0,
    );
    c.fillRect(-r * 0.12, -r * 1.12, r * 0.24, r * 0.19);
    const side = Math.ceil(r * 2 * sc.S);
    const tile = document.createElement("canvas");
    tile.width = tile.height = side;
    const tc = tile.getContext("2d"),
      im = tc.createImageData(side, side);
    for (let i = 0; i < side; i++)
      for (let j = 0; j < side; j++) {
        const u = ((i + 0.5) * 2) / side - 1,
          v = ((j + 0.5) * 2) / side - 1;
        const t = u * u + v * v;
        if (t >= 1) continue;
        const z = sqrt(1 - t);
        const light = clamp(-u * 0.6 - v * 0.7 + z * 0.5);
        const sky = smooth(0.44, -0.39, (v + 0.095 * u) * z * 2);
        const reflect = pow(1 - z, 2.8);
        const edge = exp(-((z - 0.18) ** 2) * 120);
        const stripe = exp(-((v - 0.08 + u * 0.12) ** 2) * 91) * (0.3 + 0.7 * z);
        const spot = pow(clamp(-0.48 * u - 0.54 * v + 0.691 * z), 64);
        const spec = pow(clamp(-0.48 * u - 0.54 * v + 0.691 * z), 8);
        const glitter = (random() - 0.5) * 10 + noise(u * 28, v * 148) * 6;
        const h = light * 0.54 + sky * 0.34 + spec * 0.3 - 0.14 * stripe;
        const illum = glitter + spot * 135 + reflect * 140 + edge * 34;
        const cloud = noise(13 * u, 35 * v) * 5;
        const p = 4 * (j * side + i);
        im.data[p] = 32 + 199 * h + illum + cloud + 34 * exp(-((v - 0.71) ** 2) * 30);
        im.data[p + 1] =
          37 + 154 * pow(max(h, 0), 1.6) + illum + cloud + 40 * exp(-((v - 0.71) ** 2) * 30);
        im.data[p + 2] =
          34 + 102 * pow(max(h, 0), 2.1) + illum + cloud + 32 * exp(-((v - 0.71) ** 2) * 30);
        im.data[p + 3] = 255 * clamp((1 - t) * side * 0.32);
      }
    tc.putImageData(im, 0, 0);
    c.drawImage(tile, -r, -r, r * 2, r * 2);
    c.restore();
    // 球與波面接觸處的反光
    c.beginPath();
    c.ellipse(x, y + r * 0.83, r * 0.74, r * 0.11, 0, 0, PI);
    c.lineWidth = m ? 0.9 : 1.8;
    c.strokeStyle = "rgba(255,249,220,.82)";
    c.stroke();
    for (let j = 0; j < 5; j++) {
      c.beginPath();
      c.ellipse(x, y + r * 0.81, r * (1.1 + 0.23 * j), r * (0.19 + 0.084 * j), -0.035, 0.06, PI - 0.1);
      c.strokeStyle = "rgba(255,251,224," + (0.9 - j * 0.16) + ")";
      c.lineWidth = m ? 0.7 : 1.25;
      c.stroke();
    }
  }
}
