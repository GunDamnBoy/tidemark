// 靜態海灘先顯示。GPU 只處理海面、泡沫和淹沒的潮痕，不讀回畫布像素。
(() => {
  const byId = (id) => document.getElementById(id);
  const scene = byId("tide"),
    img = scene.querySelector("img"),
    canvas = scene.querySelector("canvas");
  const control = byId("months"),
    output = byId("chosen"),
    toggle = byId("pause");
  const records = JSON.parse(byId("history").textContent);
  const mobile = matchMedia("(max-width:760px)"),
    reduce = matchMedia("(prefers-reduced-motion:reduce)");
  const level = (x) => 0.104 * Math.tanh(x * 1.28);
  const offset = level(+scene.dataset.funding);
  const percentile = +scene.dataset.vol;
  let selected = records.length - 1,
    playing = true,
    near = true,
    draw = null,
    frame = 0,
    previous = 0,
    phase = 0;
  function choose(index, focus = false) {
    if (!records[index]) return;
    selected = index;
    control.value = index;
    const [month, value, state] = records[index];
    output.textContent =
      month + "　" + state + " " + (value > 0 ? "+" : "") + value.toFixed(2).replace("-", "−");
    control.setAttribute("aria-valuetext", output.textContent);
    scene.querySelectorAll(".picked").forEach((line) => line.classList.remove("picked"));
    scene
      .querySelectorAll('[data-month="' + index + '"]')
      .forEach((line) => line.classList.add("picked"));
    if (focus) control.focus({ preventScroll: true });
    if (draw) draw(true);
  }
  control.addEventListener("input", () => choose(+control.value));
  let dragging = null;
  const drag = (e) => {
    const box = scene.getBoundingClientRect();
    const p = (e.clientX - box.left) / box.width;
    choose(Math.round(Math.max(0, Math.min(1, p)) * (records.length - 1)), true);
  };
  scene.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    scene.setPointerCapture(e.pointerId);
    dragging = e.pointerId;
    drag(e);
  });
  scene.addEventListener("pointermove", (e) => {
    if (e.pointerId === dragging) drag(e);
  });
  scene.addEventListener("lostpointercapture", () => {
    dragging = null;
  });
  if (records.length) {
    choose(selected);
    control.closest(".scrub").hidden = false;
  }
  const vs = `attribute vec2 a;varying vec2 uv;
  void main(){gl_Position=vec4(a,0.,1.);uv=vec2(.5+.5*a.x,.5-.5*a.y);}`;
  const fs = `precision highp float;
  varying vec2 uv;
  uniform sampler2D beach,noiseMap,profile;
  uniform float phase,funding,vol,phone;
  float noise(vec2 st){return texture2D(noiseMap,st/256.).r-.5;}
  float datum(float x){
    float d=.344+.306*smoothstep(.03,.9,x)+.051*sin(10.8*x+1.)+.024*sin(16.4*x-.8);
    float m=.505+.077*sin(4.2*x-2.23)+.084*x-.019*sin(10.*x);
    return mix(d,m,phone);
  }
  void main(){
    float t=phase;
    float x=uv.x;
    float irregular=.007*sin(x*35.)+.004*sin(x*64.+.8)+.002*sin(x*107.);
    float zero=datum(x)+irregular;
    float h=uv.y-zero;
    float water=h-funding;
    // 緩升、較快退去。濕沙不隨浪向外伸縮。
    float travel=sin(.78*t+6.*x+.52*sin(14.*x+.39*t));
    float amplitude=.004+.020*vol;
    float surge=amplitude*(travel+.22*sin(1.52*t+22.*x)+.12*sin(38.*x-t));
    float depth=surge-water;
    float sea=smoothstep(-.009,.025,depth);
    vec2 v=vec2(x,uv.y);
    vec2 swell=vec2(noise(v*vec2(18.,39.)+vec2(.4,-1.8)*t),
                    noise(v*vec2(52.,93.)-vec2(.68,1.8)*t));
    float front=(1.-smoothstep(.04,.14,abs(water)));
    vec2 q=vec2(x,(uv.y-funding)*.8+.1);
    q.y-=.8*surge*front;
    q+=swell*(.003+.004*vol)*sea;
    vec3 color=texture2D(beach,q).rgb;
    if(water<.06){
      // 兩個方向的短波決定反射。抵岸時浪花散開，離岸時淡出。
      vec2 k=v*vec2(120.,208.);
      vec2 slopes=texture2D(noiseMap,(k+vec2(t*1.2,-t*4.3)+swell)/256.).gb-.5;
      slopes+=.55*(texture2D(noiseMap,(k*2.15-vec2(2.1*t,t))/256.).gb-.5);
      float spec=pow(max(0.,1.-dot(slopes,slopes)),36.);
      color+=sea*(.025*slopes.y+spec*.17)*smoothstep(0.,.2,uv.y);
      float edge=depth+.012*swell.x+.004*slopes.x;
      float foam=exp(-abs(edge)*185.)*clamp(.51+slopes.y+swell.y,0.,1.);
      float breaker=abs(edge-.055-.018*sin(16.*x+.59*t)-.012*swell.y);
      foam+=.37*exp(-breaker*88.)*max(.0,slopes.x+.44);
      color=mix(color,vec3(1.,.994,.946),clamp(foam*(.46+.54*vol),0.,1.));
    }
    // 手算的一維深度剖面。海水下的線隨折射偏移，繼續下沉會消隱。
    float y=.5+2.8*(h+swell.y*(.001+.009*sea)+.0017*sin(83.*x));
    vec2 lines=texture2D(profile,vec2(clamp(y,0.,1.),.5)).rg;
    float submerged=smoothstep(-.007,.007,depth);
    color=mix(color,vec3(.36,.225,.115),lines.r*.63*(1.-submerged));
    color*=1.-lines.r*submerged*.155*exp(-max(depth,0.)*6.);
    // 月份亮線旁留一圈淡色陰影，淹沒時亮度和對比隨之降低。
    color*=1.-lines.g*(1.-lines.g)*mix(.98,.38,submerged);
    vec3 lit=mix(vec3(1.,.994,.91),vec3(1.,.986,.87),submerged);
    color=mix(color,lit,lines.g*mix(1.,.55,submerged));
    gl_FragColor=vec4(color,1.);
  }`;
  // CPU 只在切換月份時寫入剖面，動畫不用重新畫三十六條路徑。
  function profile() {
    const row = new Uint8Array(1024 * 4);
    records.forEach((r, i) => {
      const center = 1024 * (0.5 + level(r[1]) * 2.8);
      for (let j = Math.floor(center) - 10; j <= center + 10; j++) {
        const dist = Math.abs(j - center);
        row[j * 4] = Math.max(row[j * 4], Math.round(230 * Math.exp((-dist * dist) / 6)));
        if (i === selected) row[j * 4 + 1] = Math.round(255 * Math.exp((-dist * dist) / 52));
      }
    });
    return row;
  }
  function stop() {
    cancelAnimationFrame(frame);
    frame = 0;
    previous = 0;
  }
  function tick(time) {
    frame = 0;
    if (!playing || !near || !draw || document.hidden || reduce.matches) return;
    if (!previous || time - previous >= 31) {
      if (previous) phase += Math.min(0.075, (time - previous) * 0.001);
      previous = time;
      draw(false);
    }
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    stop();
    if (draw && !reduce.matches && playing && near && !document.hidden)
      frame = requestAnimationFrame(tick);
  }
  function fallback() {
    stop();
    draw = null;
    scene.classList.remove("playing");
    toggle.hidden = true;
  }
  let context;
  async function prepare() {
    if (reduce.matches) return fallback();
    await img.decode();
    if (reduce.matches) return;
    const gl = (context = canvas.getContext("webgl", {
      alpha: false,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: "low-power",
    }));
    if (!gl) return fallback();
    const program = gl.createProgram();
    for (const [type, code] of [
      [gl.VERTEX_SHADER, vs],
      [gl.FRAGMENT_SHADER, fs],
    ]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, code);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
      gl.attachShader(program, s);
      gl.deleteShader(s);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    const position = gl.getAttribLocation(program, "a");
    const b = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(position);
    gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
    const loc = (k) => gl.getUniformLocation(program, k);
    const clock = loc("phase");
    for (const [k, num] of [
      ["vol", percentile],
      ["funding", offset],
    ])
      gl.uniform1f(loc(k), num);
    const textures = ["beach", "noiseMap", "profile"].map((name, i) => {
      const texture = gl.createTexture();
      gl.activeTexture(gl.TEXTURE0 + i);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.uniform1i(loc(name), i);
      for (const dir of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
        gl.texParameteri(gl.TEXTURE_2D, dir, i === 1 ? gl.REPEAT : gl.CLAMP_TO_EDGE);
      for (const filter of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER])
        gl.texParameteri(gl.TEXTURE_2D, filter, gl.LINEAR);
      return texture;
    });
    let seed = 773;
    const noise = Uint8Array.from({ length: 256 * 256 * 4 }, () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed >>> 24;
    });
    gl.activeTexture(gl.TEXTURE1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 256, 256, 0, gl.RGBA, gl.UNSIGNED_BYTE, noise);
    draw = (refresh) => {
      if (refresh) {
        gl.activeTexture(gl.TEXTURE2);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1024, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, profile());
      }
      gl.uniform1f(clock, phase);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };
    const size = () => {
      if (!draw) return;
      const dpr = Math.min(devicePixelRatio, mobile.matches ? 1.65 : 1.25, 1820 / scene.clientWidth);
      canvas.width = Math.round(scene.clientWidth * dpr);
      canvas.height = Math.round(scene.clientHeight * dpr);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform1f(loc("phone"), +mobile.matches);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, textures[0]);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
      draw(true);
    };
    size();
    if (gl.getError() !== gl.NO_ERROR) return fallback();
    img.onload = size;
    new ResizeObserver(size).observe(scene);
    scene.classList.add("playing");
    toggle.hidden = false;
    performance.mark("tide-ready");
    sync();
  }
  function start() {
    prepare().catch((err) => {
      console.warn("Static tide", err);
      fallback();
    });
  }
  canvas.addEventListener("webglcontextlost", (e) => {
    e.preventDefault();
    fallback();
  });
  canvas.addEventListener("webglcontextrestored", start);
  toggle.addEventListener("click", () => {
    playing = !playing;
    toggle.textContent = playing ? "暫停" : "播放";
    sync();
  });
  reduce.addEventListener("change", () => (reduce.matches ? fallback() : start()));
  document.addEventListener("visibilitychange", sync);
  new IntersectionObserver(([entry]) => {
    near = entry.isIntersecting;
    sync();
  }).observe(scene);
  img
    .decode()
    .then(() =>
      requestAnimationFrame(() =>
        requestAnimationFrame(() => {
          performance.mark("tide-static");
          start();
        }),
      ),
    )
    .catch(fallback);
})();
