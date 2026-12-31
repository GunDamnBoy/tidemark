async function preview() {
  const data = await (await fetch("mock.json")).json();
  const key = new URLSearchParams(location.search).get("view") || "a";
  const el = (s) => document.querySelector(s);
  el("main").dataset.concept = key;
  const { actual_yoy_pct, target, estimate, low, high } = data.exports;
  const current = Math.round(Object.values(actual_yoy_pct).at(-1));
  const [year, month] = target.split("-").map(Number);
  const targetLabel = year + " 年 " + month + " 月";
  el(".copy").textContent =
    "美元和十年期殖利率上升，讓全球資金變緊。台灣出口年增率估計從現在的 " +
    current +
    "% 降到 " +
    estimate +
    "%，約三分之二機率落在 " +
    low +
    "% 到 " +
    high +
    "%。";
  el(".update").textContent = "更新 " + data.note.split(" ")[0] + "，每天早上 8 點";
  el(".num").textContent = estimate + "%";
  el(".caption").textContent = targetLabel + "台灣出口年增估計";
  const labels = ["平均水位", "現在", targetLabel, ...Object.keys(data.funding.parts)].join("");
  await Promise.all([
    document.fonts.load('500 16px "Noto Sans TC"', labels),
    document.fonts.load('900 52px "Noto Serif TC"', el("h1").textContent),
    document.fonts.load('500 100px "Bodoni Moda"', el(".num").textContent),
  ]);
  await document.fonts.ready;
  const canvas = el("canvas");
  const scene = makeScene(canvas, data, targetLabel);
  canvas.setAttribute(
    "aria-label",
    {
      a: "三十六個月的潮痕與通往估計月份的六道虛線",
      b: "海面低於水尺的平均水位",
      c: "四項資金因素對海面的拉力",
    }[key],
  );
  if (key === "a") drawTraces(scene);
  else drawSea(scene, key === "c");
  document.documentElement.dataset.ready = "yes";
}
preview();
