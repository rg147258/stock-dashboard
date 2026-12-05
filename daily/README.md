# 盤後觀察名單

[每日頁面](./index.html)不修改歷史快照、不連接其他機器人、不發送交易指令。從根目錄 `index.html` 的 `const E` 與 `daily/wearables.json` 聯集按代號及市場去重，不是全市場篩選，不使用快照 `P` 的圖線。

## 資料與方法

- [證交所開休市](https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?response=json&date=20260101)決定預定休市日。[市場成交月表](https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date=20261101)確認最近 242 個市場交易日；最後一日必須是目標日。臨時停市或來源未發布時，不拿昨天報價替代。
- 當日股價、成交股數取自[上市每日收盤行情](https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20261130&type=ALLBUT0999&response=json)及[上櫃每日收盤行情](https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date=2026/11/30&response=json)。櫃買備援可取[官方 OpenAPI 最新報表](https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes)，逐筆要求目標交易日，不接受舊資料。核對報表日期、欄位與代號。若某市場失聯，不影響另一市場的判讀。
- [Yahoo 財經](https://query1.finance.yahoo.com/v8/finance/chart/2330.TW?range=2y&interval=1d&events=div%2Csplits)提供歷史收盤、成交量、公司行動。取每日 `close`，以新臺幣分為單位，不取 `adjclose`。來源可能回溯修訂股價或調整分割，並非逐筆成交紀錄。有效的當日來源價格與官方不合則排除。缺價、無成交不補值；近五個交易日有配息、242 日內有拆併股等已報事件，或單日變動逾 10.5% 均排除。這可能排除真實跳漲，也無法辨識所有公司行動。
- M 為含當日的 240 日簡單移動平均、C 為收盤價。①② 都要求 `C(t−1) ≤ M(t−1)`、`C(t) > M(t)`、`M(t) > M(t−1)`。① 另要求 `M(t−1) ≤ M(t−2)`；② 另要求 `M(t−1) > M(t−2)`。用十進位價格與整窗總和比較，非用展示的小數反推。**均為原價參考變體，不等同原還原策略，不沿用量能、評分或其他條件。**

## 本機執行

於儲存庫根目錄以 Python 3.10 以上執行，可直接使用標準函式庫；建議安裝與排程相同的 `requests==2.34.2` 以改善來源相容性：

```sh
python -B -m unittest discover -s daily -v
python -B daily/signals.py --out ../daily-verification
python -B daily/signals.py --date 2026-11-30 --out ../daily-verification
python -m http.server 8000
```

開啟 `http://localhost:8000/daily/?sample=1` 查看固定日期實測報告。`--date` 僅供以目前來源查核，不是當時可知的回測。每個交易日保存 `reports/days/YYYY-MM-DD.json`，最新檔為 `reports/latest.json`。工作流程只快取已結束月份的官方市場月表，當月重新取回。重跑保留同日已驗證判讀，只補未驗證股票；名單或規則版本變更則拒絕混併。只有完整涵蓋時的零筆符合可稱為全名單無訊號。預定休市或未到臺北 13:45 不新增資料；來源中斷會令工作失敗；若同日已有可用判讀，整體來源故障不覆蓋原報告，請以 Actions 記錄查看本次中斷。

## 隨附實測存檔

2026-11-30：108 檔中 95 檔可判讀（上市 71、上櫃 24），① 1 檔、② 24 檔。未涵蓋 13 檔：7 檔價格跳動、5 檔公司行動或近五日配息、1 檔缺價或無成交。這是固定歷日，不是持續更新的結果。驗證頁面狀態可執行 `node daily/test-page.cjs`。

## 整合、部署與驗收

1. 維護者將 `daily/` 與 `.github/workflows/daily-signals.yml` 整合到預設分支。歷史頁可放 `<a href="daily/">盤後觀察名單</a>`；無須更動其他機器人。
2. 此庫 `rg147258/stock-dashboard` 預設分支是 `main`，Pages 來源為 `main` 的 `/`。保留原設定即可提供每日頁。公開資料另存 `daily-signals-data`，透過 `raw.githubusercontent.com` 讀取，不依賴工作流程推送觸發 Pages 重建。移轉儲存庫或使用私有庫需調整每日頁資料網址；勿在網頁放權杖。
3. 啟用 Actions；允許工作使用 `contents: write` 並建立／更新 `daily-signals-data`，確認組織及分支規則未阻擋。無須 Pages、議題權限或其他機器人密鑰。發布只接受預設分支，不強推、不寫網站分支。
4. 在交易日臺北 13:45 後，於 Actions →「台股盤後觀察名單」手動選預設分支執行。檢查測試、涵蓋數、資料分支提交及推送後的讀回驗證。排程為平日 UTC `17 6-9 * * 1-5`（臺北 14:17、15:17、16:17、17:17），GitHub 有時延遲。休市或收盤前手動執行不代表已驗證發布。
5. 開啟 `https://rg147258.github.io/stock-dashboard/daily/`，確認標示「最新一份報告」而非「實測存檔」，日期和涵蓋數須與資料分支的 JSON 相符；CDN 可能短暫快取。同日再執行不應有重複訊號，資料未變則不新增提交。首次部署前遠端報告不存在會明示尚未發布，不會自動拿實測存檔冒充今天。

## 歷史 K 線持續更新

同一排程會**平行**啟動 `charts`，與報告的 `publish` 各有獨立鎖及資料分支，不需等對方成功。請另允許 Actions 建立及寫入 `chart-history-data`。首次從網站 `history/` 的離線快照建立底稿，核對觀察名單（目前 124 檔）後，逐檔由最後一根實際日 K 的隔日起補到目標日。來源為 FinMind TaiwanStockPrice 未還原日 OHLCV，單位新臺幣、股；拒絕代號或日期不符，不以收盤價推算其他欄位。週／月線仍由真實日 K 聚合。

- `data/<code>.json` 內每列為 `[日期, 開, 高, 低, 收, 成交股數]`；`manifest.json` 的 `stocks[代號].last` 才是該股最新實際日期，`latest` 是全名單中最新一根，不能當作所有股票都已更新。
- `targetDate` 是此次目標日。`status=complete` 表示每檔都有當日有效 K，不保證歷史無缺日；`partial` 原因見 `issues`，保留舊線及其他成功更新的結果，該工作標記失敗供追查。缺值／錯價不補造；`omitted` 記錄已辨識的異常列。市場休市標 `closed`，不抓取行情、不新增假 K。行事曆不可驗證時不發布。當日尚未到臺北 13:45 不執行。
- 同日重跑只向來源請求仍缺當日 K 的股票；全部到齊或已確認休市即不再下載。指定比已發布範圍或最近目標更早的日期不回捲，此功能不是歷史修價工具。首次指定早於離線資料的日期只建立快照底稿。
- 本機驗證（輸出指定到空目錄，不會推送）：`python -B daily/update_charts.py --out ../chart-verification --date 2026-12-04`。需安裝 `requests`。
- 推至預設分支後手動驗收：`gh workflow run daily-signals.yml -R rg147258/stock-dashboard --ref main -f trade_date=2026-12-04`（改為待更新的已收盤交易日，亦可省略日期使用臺北當日）。用 `gh run list -R rg147258/stock-dashboard --workflow daily-signals.yml --event workflow_dispatch` 找到 run ID，再 `gh run view RUN_ID -R rg147258/stock-dashboard --log`。核對 `https://raw.githubusercontent.com/rg147258/stock-dashboard/chart-history-data/manifest.json` 的狀態與各股最後日期，並抽查同分支的 `data/2330.json`；不要僅以排程已啟用判定成功。
