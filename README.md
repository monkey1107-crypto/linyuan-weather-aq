# 南高雄＋東港 空品與天氣溫濕度趨勢儀表板

透過 GitHub Actions 每 2 小時自動抓取公開資料，生成靜態 SVG 網頁並部署至 GitHub Pages（含 45 天自動 keep-alive 心跳機制避免 60 天無 commit 停用排程）：

| 頁面 | 地區 | 環境部測站 |
|---|---|---|
| `index.html` | 林園區 | 林園 |
| `xiaogang.html` | 小港區 | 小港 |
| `qianzhen.html` | 前鎮區 | 前鎮 |
| `fengshan.html` | 鳳山區 | 鳳山（交通測站，設在路邊） |
| `niaosong.html` | 鳥松區 | 仁武（無鳥松站，代用） |
| `daliao.html` | 大寮區 | 大寮 |
| `donggang.html` | 屏東東港鎮 | 林園（無東港站，代用） |

新版在 `beta/` 下，檔名相同；新版快訊是 `beta/news-<id>.html`。兩版頁首都有「原版／新版」切換。

## 快訊規則（`rss_pipeline.py`）

- `FRESH_DAYS = 3`：超過 3 天的收進「較舊」。標題寫有未來 30 天內日期的公告、仍在進行的官方活動不收；標題日期早已過去的（被重新標日期的舊聞）直接收。
- `MAX_PER_MEDIA = 2`：每個版塊同一家媒體第 3 則起排到後面。
- 媒體 RSS 只收標題提到本區域的新聞，保留 7 天。
- 「已看過」只記在讀者自己的瀏覽器（localStorage `newsRead`，45 天），兩版共用，不會上傳。

## 資料來源與授權

- **交通部中央氣象署（CWA）開放資料**（`F-D0047-065`）：[政府資料開放授權條款第 1 版](https://data.gov.tw/license)
- **環境部（MOENV）環境資料開放平臺**（`aqx_p_432`）：[政府資料開放授權條款第 1 版](https://data.gov.tw/license)
- **Open-Meteo**（Weather & Air Quality API）：[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)；空氣品質模式資料源自 **歐盟 Copernicus 大氣監測服務（CAMS）**

## GitHub Actions Secrets 設定

請於 Repo 的 `Settings → Secrets and variables → Actions` 設定：
- `CWA_API_KEY`
- `MOENV_API_KEY`
