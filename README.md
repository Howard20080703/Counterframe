# Counterframe 3.3.4

macOS 與 Windows 的 YouTube 訂閱數與 Instagram 追蹤數工作台。兩個平台各有自己的 OBS 網址和外觀，可同時放進同一個場景。YouTube 使用獨立的背景瀏覽器讀取 Studio，Instagram 透過 Meta 官方 API 查詢。

## 開始直播

1. macOS 13 以上請開啟 **Counterframe.app**，並將 **Counterframe 背景啟動.app** 留在同一個資料夾。Windows 10／11 x64 請完整解壓縮 **Counterframe-Windows-x64.zip**，開啟 **Counterframe.exe**。
2. 安裝 Google Chrome 或 Microsoft Edge。在「設定頻道」貼上頻道網址、中文 `@代稱` 或 UC 頻道 ID，按「儲存並連接」。工作台會在背景載入該頻道的官方即時訂閱數頁。
3. 首次使用或登入過期時，按工作台的 Google 登入按鈕，用能管理該頻道的帳號自行完成雙重驗證。Google 帳戶選擇頁會出現在前景。完成登入後回工作台按「已登入，開始背景讀取」，工作台會正常結束專用登入視窗，並把同一份登入狀態交給背景瀏覽器。若你已自行結束專用瀏覽器，工作台也會自動接回。
4. 桌面「看板預覽」會跟隨 Studio 的完整讀數。切換到外觀設定時仍可查看變化。來源或本機服務斷線時，預覽顯示等待狀態，OBS 看板轉為透明。若需要固定讀數，可使用「手動輸入訂閱數」。
5. 在同機 OBS 新增「瀏覽器」來源，貼上工作台的看板網址即可。看板會讀取瀏覽器來源的寬高，在這個框內水平、垂直置中。預設沿用字級，框較小時等比例縮小，也可在「看板外觀」選擇放大填滿可用空間。改變字體、位數或來源寬高後會重新置中。若升級時 OBS 已開著舊看板，在該來源按一次「重新整理」即可載入新版。OBS 的紅框由場景中的來源尺寸與變形決定。在 OBS 拖曳或裁切來源，仍由 OBS 管理。[OBS 瀏覽器來源](https://obsproject.com/kb/browser-source)
6. 在工作台右上角開啟「偏好設定」，選擇繁體中文或 English，並選擇淺色、深色或跟隨系統。這些選擇會保存在這台電腦。OBS 圖層的字色、背景與圖示由「看板外觀」控制。

**下次開播**，雙擊 Mac 的 **Counterframe 背景啟動.app** 或 Windows 的 **Counterframe-Background.exe**。已儲存頻道且專用瀏覽器仍登入時，只有背景服務和隱藏的瀏覽器運作。OBS 可直接載入上次的看板網址。需要重新驗證時，請打開工作台處理。

公開的本機路徑 `/board` 專供 OBS 顯示。工作台與設定寫入只提供給桌面程式的專用工作階段。舊版曾使用的根網址 `/` 在此版本不提供控制台。啟動時會選用 5091、5092 或 5093 中可用的連接埠，並記住選擇。更新 OBS 時請以桌面工作台顯示的網址為準。

## 看板外觀

在工作台頂部切換 YouTube 或 Instagram，即可編輯該平台的來源與外觀。切換頁面時會暫存這個視窗中尚未套用的外觀草稿。

從預覽下方按「編輯標題」，可將「訂閱人數」改成自己的文字，選用獨立的本機字體及相對字級。標題可跟隨樣式、在所有樣式顯示，或隱藏。工作台會立即預覽，按「套用到看板」後 OBS 才會更新。介面語言切換時會保留你輸入的文字。

在「看板外觀」從清單挑選已安裝的字體。清單會顯示字體本身提供的中文名稱，並將能顯示「訂閱人數」四字的字體放在同一組。選取後可立即對照十個數字、中文樣本與看板預覽，再按「套用到看板」送到 OBS。某個字面缺字時，介面會提示哪些字要由備用字體補上。安裝新字體後，重新啟動桌面服務可更新清單。

字重選單會依本機安裝的字族列出實際字面。具有可變字重軸的字體也能在支援範圍內調整。字級、描邊和框線可分別調整。數字與名牌背景可分別設定單色、雙色線性漸層、起訖色與角度。陰影深淺可從 0% 調至 100%，套用於數字與內建圖示。整體不透明度會一起調整文字、圖示與框線。使用名牌或綠幕時，也能單獨調淡底色或背景漸層，讓直播畫面透出來。可沿用內建雙人圖示、選用本機 PNG、JPEG、WebP 或隱藏圖示。

跳數可選滾動、淡入淡出或直接切換。滾動隨增減改變方向，只動畫有變化的位置；可調整時間為 100 至 1200 毫秒。動畫設定旁的試播區可檢查進位與退位，桌面主預覽會繼續顯示當下的來源讀數。「套用到看板」後，實際 OBS 來源會自動更新樣式。渲染器會尊重系統的減少動態效果設定。

## Instagram 追蹤人數

1. 在工作台頂部選 **Instagram**，打開「數字來源」。選擇與權杖相符的登入方式。Instagram Login 需要專業帳號的 `instagram_business_basic` 權限。Facebook Login 需填寫 Instagram 專業帳號的數字 ID，並授權 `instagram_basic` 與 `pages_read_engagement`。[Meta Instagram Platform](https://developers.facebook.com/documentation/instagram-platform/)
2. 將存取權杖輸入工作台的密碼欄，按「連接 Instagram」。服務讀取 Meta 回傳的完整 `followers_count`，預覽下方顯示上次成功查詢時間。同一部電腦上的工作台和 OBS 共用查詢。一般約每 20 秒查詢一次，若受限流則會延後，實際人數更新時間由 Meta 決定。[Meta IG User](https://developers.facebook.com/docs/graph-api/reference/shadow-ig-user/)
3. 在 OBS 新增另一個瀏覽器來源，貼上 Instagram 頁面提供的網址。預設為 `http://127.0.0.1:5091/board/instagram`，YouTube 則使用 `/board`。尚未連線、讀數失效或中斷連線時，IG 看板會轉為透明。

權杖僅存在本機服務記憶體，背景服務結束後需要重新連接。舊版 IG 工具的登入屬於原瀏覽器。使用 Counterframe 時可直接在工作台完成連接。

## 資料與平台限制

專用瀏覽器負責保存自己的 Google 登入狀態。Counterframe 透過程序間的私有管線讀取指定頻道 Studio 即時訂閱數頁的數字，連續兩次讀值相同才更新看板。程式不讀取你日常瀏覽器的設定檔或 Cookie，也不要求螢幕錄製或輔助使用權限。如果 Studio 先顯示瀏覽器相容性提示，讀取器會核對同頻道的官方「直接前往 YouTube 工作室」連結，有此選項才會繼續。正常讀取時會執行一個獨立瀏覽器，其記憶體用量會隨網頁而變動。Studio 的版面變動可能需要更新讀取程式。[Chrome 無視窗模式](https://developer.chrome.com/docs/automation-and-testing/headless)

YouTube 在創作者的 Studio 提供即時訂閱數，一次更新可能跨過多位。公開的 Data API 將訂閱總數向下截至三位有效數字。YouTube 條款限制自動化存取，本專案未取得 YouTube 書面許可，使用及公開散布時應確認適用授權。[Studio 即時訂閱數](https://support.google.com/youtube/answer/6051134?hl=zh-Hant) · [Data API 精度](https://developers.google.com/youtube/data/reference/rest/v3/channels) · [YouTube 服務條款](https://www.youtube.com/t/terms?hl=zh-TW&gl=TW)

桌面預覽及 OBS 優先使用本機字型名稱載入正確的字面。瀏覽器無法直接載入時，工作台會依字型檔的嵌入與子集標記，在本機產生只供看板顯示的字形。字體檔留在自己的電腦，發行包不會夾帶個人安裝的字體。遇到缺字或無法載入的字面，工作台會顯示說明。

外觀、字體與頻道捷徑存於 macOS 的 `~/Library/Application Support/Counterframe/studio-desktop-3.3/` 或 Windows 的 `%LOCALAPPDATA%\Counterframe\studio-desktop-3.3\`。首次啟動會匯入舊版已儲存的頻道、樣式與埠號。此目錄的 `browser-profile` 是專用登入資料，請勿隨開源專案分發。讀數只保存在記憶體。桌面或 OBS 仍連線時服務會繼續工作，最後一個用戶端離線約三分鐘後退出。

## 從原始碼建置

macOS 需要 Xcode Command Line Tools、python.org universal2 Python 3.13、PyInstaller 6.22.0 與純 Python 的 fontTools 4.69.1。

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install pyinstaller==6.22.0
.venv/bin/python -m pip install https://files.pythonhosted.org/packages/43/ef/3575cacafe63d7d78b639e815bb3637cd0a66c6365efc5aed636a92cdb12/fonttools-4.69.1-py3-none-any.whl#sha256=20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835
PYTHON="$PWD/.venv/bin/python" desktop/macos/build.sh
open release/3.3.4/Counterframe.app
```

Windows 版可用 Python 3、Zig 0.14.1 與 curl 建置。執行 `python3 -B desktop/windows/build.py`，腳本會核對 Windows 可攜式 Python 與 fontTools 的 SHA-256、編譯啟動器，並封裝執行環境。在已安裝 fontTools 的 Python 環境中，服務測試可執行 `python3 -B -m unittest discover -s tests`。單獨執行 `counter.py` 只會啟動本機服務。Mac 發行包使用 ad-hoc 簽章，Windows 執行檔未簽章。

Counterframe 程式與內建雙人圖示採 MIT 授權。第三方執行環境、商標和使用者的字型及圖片各依其授權條款。[MIT 授權](LICENSE)
