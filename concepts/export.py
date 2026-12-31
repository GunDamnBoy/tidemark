"""Export six fixed-size screenshots with Chrome, plus a Canvas contact sheet."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
SIZES = {"desktop": (1440, 900), "mobile": (390, 844)}
NAMES = ["甲　潮痕", "乙　水尺", "丙　四股拉力"]


def local(route):
    name = route.request.url.split("/")[3].split("?")[0] or "index.html"
    if name in (
        "index.html",
        "paint.js",
        "main.js",
        "sea.js",
        "traces.js",
        "mock.json",
    ):
        route.fulfill(path=ROOT / name)
    else:
        route.abort()


def export(out):
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(locale="zh-TW", device_scale_factor=1)
        ctx.route("http://localhost:8710/**", local)
        copy = None
        for key in "abc":
            for layout, (width, height) in SIZES.items():
                page = ctx.new_page()
                page.set_viewport_size({"width": width, "height": height})
                page.goto("http://localhost:8710/?view=" + key, timeout=90000)
                page.wait_for_selector("html[data-ready=yes]", timeout=60000)
                assert page.evaluate("document.documentElement.scrollWidth") == width
                assert page.evaluate("document.documentElement.scrollHeight") == height
                fonts = page.evaluate("""() => Array.from(document.fonts)
                    .filter(f=>f.status==='loaded').map(f=>f.family)""")
                assert {"Bodoni Moda", "Noto Serif TC", "Noto Sans TC"} <= set(fonts)
                content = page.locator("body").text_content().strip()
                if copy is None:
                    copy = content
                assert content == copy
                file = f"{key}-{layout}.png"
                page.screenshot(path=out / file)
                print(file, width, height, flush=True)
                if key != "c" or layout != "mobile":
                    page.close()

        ctx.route(
            "http://localhost:8710/img/*",
            lambda route: route.fulfill(path=out / route.request.url.split("/")[-1]),
        )
        notes = json.loads((ROOT / "notes.json").read_text(encoding="utf8"))
        page.evaluate(
            """async ({names,notes})=>{
          const c=document.createElement('canvas'); c.width=4320;c.height=1920;
          const g=c.getContext('2d');
          g.fillStyle='#f9f5ec';g.fillRect(0,0,c.width,c.height);
          const all=names.join('')+notes.flat().join('');
          await Promise.all([document.fonts.load('900 52px "Noto Serif TC"',all),
            document.fonts.load('400 34px "Noto Sans TC"',all)]);
          async function picture(file,x,y){
            const im=new Image();im.src='/img/'+file+'.png';await im.decode();
            g.drawImage(im,x,y);
          }
          for(let i=0;i<3;i++){
            const x=i*1440;
            g.fillStyle='#17323a';g.font='900 52px "Noto Serif TC"';
            g.fillText(names[i],x+58,81);
            await picture('abc'[i]+'-desktop',x,120);
            await picture('abc'[i]+'-mobile',x+58,1048);
            g.fillStyle='#17323a';g.font='400 34px "Noto Sans TC"';
            let y=1260;
            for(const s of notes[i]){
              let line='';
              for(const ch of s){
                if(g.measureText(line+ch).width>800&&!('，。；、'.includes(ch))){
                  g.fillText(line,x+512,y);y+=57;line='';
                }
                line+=ch;
              }
              g.fillText(line,x+512,y);y+=112;
            }
            if(i){g.fillStyle='#b7ae9c';g.fillRect(x,0,2,120);g.fillRect(x,1020,2,900)}
          }
          document.body.replaceChildren(c);
        }""",
            {"names": NAMES, "notes": notes},
        )
        page.set_viewport_size({"width": 4320, "height": 1920})
        page.screenshot(path=out / "comparison.png")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path, help="PNG output directory outside the repo")
    export(parser.parse_args().out.resolve())
