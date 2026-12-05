# 高雄市林園區 空品與天氣溫濕度趨勢儀表板

透過 GitHub Actions 每 3 小時自動抓取以下公開資料源，生成靜態 SVG 網頁並部署至 GitHub Pages：

- **環境部（MOENV）開放資料**：林園測站即時空氣品質（`aqx_p_432`）
- **中央氣象署（CWA）開放資料**：林園區未來 72 小時逐時／逐 3 小時預報（`F-D0047-065`）
- **Open-Meteo**：去年與今年同期氣候與空氣品質歷史歸檔及 72 小時預報

## GitHub Actions Secrets 設定

請於 Repo 的 `Settings → Secrets and variables → Actions` 設定：
- `CWA_API_KEY`
- `MOENV_API_KEY`
