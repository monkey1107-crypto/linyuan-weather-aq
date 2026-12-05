# 高雄市林園區／小港區 空品與天氣溫濕度趨勢儀表板

透過 GitHub Actions 每 3 小時自動抓取公開資料，生成靜態 SVG 網頁並部署至 GitHub Pages（含 45 天自動 keep-alive 心跳機制避免 60 天無 commit 停用排程）：

- `index.html`：高雄市林園區（環境部林園測站公開座標 `22.4795°N, 120.41175°E`）
- `xiaogang.html`：高雄市小港區（環境部小港測站公開座標 `22.565832°N, 120.33774°E`）

## 資料來源與授權

- **交通部中央氣象署（CWA）開放資料**（`F-D0047-065`）：[政府資料開放授權條款第 1 版](https://data.gov.tw/license)
- **環境部（MOENV）環境資料開放平臺**（`aqx_p_432`）：[政府資料開放授權條款第 1 版](https://data.gov.tw/license)
- **Open-Meteo**（Weather & Air Quality API）：[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)；空氣品質模式資料源自 **歐盟 Copernicus 大氣監測服務（CAMS）**

## GitHub Actions Secrets 設定

請於 Repo 的 `Settings → Secrets and variables → Actions` 設定：
- `CWA_API_KEY`
- `MOENV_API_KEY`
