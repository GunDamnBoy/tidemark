# 潮信 Tidemark｜資金景氣預測

全球資金與半年後的景氣。「潮痕」用水位表示資金鬆緊，浪幅對應台股波動百分位，虛線終點表示半年後的台灣出口年增估計。僅供內部參考，非商業用途，非投資建議。

## 在本機試算

使用 Python 3.12、curl 和下列套件。輸出目錄必須尚未存在，目錄內的 index.html 可離線開啟。

```sh
python3 -m pip install -r requirements.txt
python3 build.py --trial ../tidemark-preview
python3 -m unittest -v
```

試跑只讀既有紀錄，不會存檔、評分或更新工作樹。可加上 `--inputs /path/to/raw` 讀取本機輸入。測試日期固定為 2026-12-31，要重算標準答案請使用新版規格包，解壓於 repo 外。

```sh
TIDEMARK_SPEC=/path/to/unpacked-spec python3 -m unittest -v
```

若未指定 TIDEMARK_SPEC，會略過需要私有資料的整合測試。請勿提交 fixture、原始行情或下載快取。

## 檢視潮痕

將 `index.html` 和 `web/` 放在同一層。執行 `python3 -m http.server 8000 --bind 127.0.0.1`，再開啟 http://127.0.0.1:8000/ 查看 WebGL 海浪。拖曳海面或使用月份滑桿的方向鍵選取月份。Home、End 可跳到最早、最新一筆。瀏覽器限制本機檔案貼圖、無 WebGL 或設定減少動態時仍可看靜態潮痕。

每日建置沿用既有模型。`engine/history.py` 在 `daily.json` 附上 `funding_history`（36 個月）和 `export_history`（24 個月）。`engine/page.py` 直接輸出文字、圖和表格，`web/tide.js` 只處理互動與海浪。字型為本機子集，授權見 `web/FONT-LICENSES.txt`。

## 計算與資料

- `engine/sources.py` 抓取 FRED 各序列、Yahoo Finance 日線與 taiwan-gauge 的出口 CSV。逐一檢查格式、代號、日期、欄位、幣別與數量級。FRED CSV 沒有單位欄，數量級檢查不能保證辨識所有單位變動。
- `engine/model.py` 保留 2026-12-31 修訂版的回歸式、回測期間、四個等權因子與對照組。年化波動 ≤ 0.01% 先視作缺值，再按週取樣、至多向前填六週並取對數。美元指數從 1990 年開始。
- `engine/calculate.py` 的台灣、美國月度數據與放款標準落後一個月，韓國落後兩個月，中國落後三個月。日頻政策利率依參考模型處理。每日來源失敗時，受影響項目保留前次試算和日期，其他項目照常重算。沒有前值可沿用時中止發布。
- `data/index.json` 提供台北更新時間、來源狀態與摘要，export_est 為百分比。trial 表示這次建置沒有正式存檔。pending 若存在，列出尚未取得基準期資料的項目。完整計算結果在 `data/daily.json`，spread 為兩年期殖利率與政策利率差。
- `engine/page.py` 僅用規則產生文字。每日試算和正式預測分開，無原始行情下載連結。

## 正式更新與對帳

`python3 build.py --publish` 會更新本機工作樹。更新程序先在暫存目錄完成下載、計算、存檔及驗證，再由 Actions 用一次 Git push 發布指明的檔案。失敗不推送，遇到競爭寫入也不強推。正式預測逐項存檔。某個來源失敗或基準期資料未到齊時，只有用到它的項目列為待補，下一次重試，其他項目照常存檔。CPI 實際值公布後就不再補存。

週期從台北週一算起。月預測以最近完整月份的月底截斷輸入，週預測以上週五截斷。每次以項目和基準組合為唯一 id。CPI 目標為基準月，聯準會為三個月後，出口與許可為六個月後，放款為十二個月後，波動為四週後。

| 檔案 | 紀錄方式 |
| --- | --- |
| data/forecasts.csv | 首次存檔後不覆寫，估計、上下限和對照使用相同單位。經濟模型保留 value 和 control，波動對照用基準的 20 日年化波動 now。 |
| data/scores.csv | 目標期資料公布後首次對帳。誤差為估計減實際，含上下界，絕對誤差嚴格較小才算勝過對照。每項滿六次才顯示區間命中率。 |
| data/revisions.csv | 每次實際值修正另記，保留首次對帳與歷次修正。 |

出口、許可、放款與 CPI 的帳本採對數點。首頁出口、許可與放款轉為百分比。利率以百分點表示。波動使用年化百分比。一般區間取估計加減 err，波動區間取估計乘上 exp(±err_log)。約三分之二機率落在這個範圍。

## 排程

比照 fear-panel，根目錄的 `trigger` 是檔案。`clock/install.sh` 供日後在台北時區的 Mac mini 上手動設定 launchd，使用獨立 SSH 工作副本。`clock/trigger.sh` 每天 08:00 更新 trigger，失敗每分鐘重試，最多五次。安裝檔不會自動執行。

`.github/workflows/update.yml` 僅允許 main 執行更新，觸發條件為 trigger 變更、手動或台北 08:17、09:17、10:17、12:17 的備援排程。當天完整成功就略過，部分失敗與試跑都不會阻擋正式更新。工作流程沒有開啟 GitHub Pages 的步驟。
