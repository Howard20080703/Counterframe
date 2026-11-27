# Counterframe

**繁體中文** · [English](README.en.md)

把自己頻道的 YouTube 訂閱數和 Instagram 追蹤數放進 OBS。Counterframe 在 Mac 或 Windows 上提供兩個獨立看板，每個都能選字體、做漸層、調透明度。Google 登入與雙重驗證在官方頁面完成，OBS 只需要一個本機網址。

## 下載與開啟

| 你的電腦 | 下載 | 解壓縮後 |
| --- | --- | --- |
| macOS 13 以上，Apple Silicon 或 Intel | [下載 macOS 版](https://github.com/Howard20080703/Counterframe/releases/latest/download/Counterframe-macOS.zip) | 雙擊 `Counterframe.app`。將 `Counterframe 背景啟動.app` 留在同一個資料夾。 |
| Windows 10／11，x64 | [下載 Windows 版](https://github.com/Howard20080703/Counterframe/releases/latest/download/Counterframe-Windows-x64.zip) | 先將整個 ZIP 解壓縮，再雙擊 `Counterframe.exe`。 |

Windows 的工作台與兩個系統的 YouTube 背景讀取都需要 Google Chrome 或 Microsoft Edge。Mac 發行檔使用 ad-hoc 簽章，Windows 執行檔尚未簽章。各版本的更新說明、原始碼 ZIP 和 SHA-256 校驗清單都放在發行頁。[所有版本](https://github.com/Howard20080703/Counterframe/releases)

如需核對下載檔，macOS 可執行 `shasum -a 256 Counterframe-macOS.zip`，Windows PowerShell 可執行 `Get-FileHash .\Counterframe-Windows-x64.zip -Algorithm SHA256`。將輸出與該版本 `SHA256SUMS` 的對應檔名比對。

![淺色工作台，左側可調整透明度與陰影，右側預覽漸層名牌上的示範數字 12,345](docs/images/workspace-zh.png)

*圖中使用手動輸入的示範數字。你可以先試做看板，再連接自己的頻道。*

## 第一次使用 YouTube 訂閱數

1. 開啟工作台，選 **YouTube → 數字來源 → 設定頻道**。
2. 貼上頻道網址、`@代稱` 或完整的 `UC` 頻道 ID，按 **儲存並連接**。中文代稱和瀏覽器複製出來的百分比編碼網址都可以，例如 `https://www.youtube.com/@範例頻道`。
3. 首次使用或登入過期時，按 **登入 Google 帳戶**。在出現的 Google 視窗，用能管理該頻道的帳戶完成登入及雙重驗證，再回工作台按 **已登入，開始背景讀取**。
4. 預覽出現 **Studio 即時讀數** 和完整數字後，即可加入 OBS。之後讀取在背景進行，不必分享螢幕、裁切畫面或安裝瀏覽器擴充功能。

![深色工作台展開 YouTube 頻道設定，可貼上網址、代稱或頻道 ID](docs/images/source-zh.png)

**想先試播**，可展開 **手動輸入訂閱數**，輸入 `9999` 並套用，再改成 `10000`，觀察進位、逗號和置中效果。工作台會標示手動模式。準備讀取真實數字時，回到 YouTube Studio 區連接頻道即可。

## 連接 Instagram 追蹤數

支援 Instagram **創作者或商業帳號**。先準備該帳號在 Meta 核發的存取權杖，切換到 **Instagram → 數字來源**，依權杖的登入方式填寫。

| 權杖來源 | 工作台需要的資料和權限 |
| --- | --- |
| Instagram Login | 存取權杖，具有 `instagram_business_basic` 權限。[Meta 設定說明](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login) |
| Facebook Login | 存取權杖、Instagram 專業帳號的數字 ID，以及 `instagram_basic` 和 `pages_read_engagement` 權限。[Meta 設定說明](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login) |

按 **連接 Instagram** 後，Counterframe 會向 Meta 查詢 `followers_count`，並在工作台顯示上次成功讀取時間。一般約每 20 秒查詢一次，平台限制頻率時會延後重試。權杖只保存在服務記憶體，重新啟動服務後需要再次輸入。[Meta Instagram Platform](https://developers.facebook.com/documentation/instagram-platform/)

## 把看板加入 OBS

1. 在 Counterframe 選擇要顯示的平台，於預覽下方的 **OBS 瀏覽器來源** 按 **複製網址**。
2. 在同一台電腦的 OBS，從 **來源 → ＋ → 瀏覽器** 新增來源。「本機檔案」保持未勾選，把剛剛複製的網址貼到 **網址** 欄位並確定。
3. 在場景中拖曳來源到要顯示的位置。數字會在來源框內水平、垂直置中。從工作台的 **看板外觀 → 適應 OBS 來源尺寸** 可選擇保留設計字級，或讓看板等比放大填滿可用空間。
4. 要同時顯示兩個平台，切換到另一個看板，再複製它的網址，另建一個瀏覽器來源。[OBS 瀏覽器來源說明](https://obsproject.com/kb/browser-source)

| 看板 | 預設本機網址 |
| --- | --- |
| YouTube 訂閱數 | `http://127.0.0.1:5091/board` |
| Instagram 追蹤數 | `http://127.0.0.1:5091/board/instagram` |

如果 5091 已被占用，工作台可能選用 5092 或 5093，請以「複製網址」取得的位址為準。下次開播可直接執行 **Counterframe 背景啟動.app** 或 **Counterframe-Background.exe**。OBS 持續載入看板時可以關掉工作台。工作台和 OBS 都停止使用約三分鐘後，背景服務會自動結束。

## 設計自己的看板

在 **看板外觀** 編輯時，右側以目前讀數預覽。滿意後按 **套用到看板**，才會更新直播畫面。YouTube 與 Instagram 分別儲存外觀。

| 想調整的項目 | 在工作台怎麼做 |
| --- | --- |
| 完全透明的浮字、深色名牌或綠幕框 | 從三個樣式選一個起點，再調底色、外框寬度和圖示。 |
| 半透明底板、清晰的數字 | 選深色名牌或經典綠幕，將「看板不透明度」保留在 100%，只降低「背景不透明度」。單色和漸層背景都適用。 |
| 數字陰影 | 在「透明與陰影」把「數字陰影深淺」設為 0% 至 100%。數字和內建雙人圖示會一起變化。 |
| 中文標題與數字字體 | 在預覽下方按「編輯標題」輸入文字，可為標題另選字體。數字字體清單來自本機，字重選項依實際安裝的字面或可變字重範圍顯示。 |
| 漸層、描邊與圖示 | 在「字色與描邊」或「背景、外框與圖示」選兩個顏色和方向。可使用內建雙人圖示、自己的 PNG／JPEG／WebP 圖片，或隱藏圖示。 |
| 進位與退位動畫 | 在「數字跳轉動畫」選逐位滾動、逐位淡化或直接切換。動畫可調 100–1200 毫秒，按「試播進位與退位」可重播範例。 |

工作台右上角的 **偏好設定** 可切換繁體中文、英文，以及淺色、深色或跟隨系統。這裡調整的是工作台本身的介面。

## 常見問題

| 遇到的情況 | 可以先做什麼 |
| --- | --- |
| 平常的 Chrome 已登入，工作台仍等候登入 | 在工作台按「登入 Google 帳戶」。Counterframe 使用獨立設定檔，請在這個視窗驗證，回工作台完成背景連接。 |
| 預覽有數字，但 OBS 裡是空的 | 確認兩者在同一台電腦，從正確的平台頁重新複製網址。也檢查「看板不透明度」是否為 0%。升級後可在既有 OBS 來源按一次「重新整理」。 |
| 改了字體或陰影，只有工作台變化 | 按「套用到看板」。若只有部分字形仍用原字體，看字體預覽的缺字提示。新安裝的字體要重新啟動服務才會列入清單。 |
| 訂閱數直接跳過一位 | Studio 可能一次更新多位。Counterframe 會等連續兩次讀到相同的完整數字再更新。 |
| IG 權杖失效或資料過期 | 確認權杖類型、權限與帳號 ID，再按「連接 Instagram」。遭到限流時請等候重試，失效讀數會從 OBS 看板隱藏。 |

## 資料存放與平台限制

Google 登入狀態由專用瀏覽器保存在這台電腦。外觀、頻道捷徑及連接埠也保存在本機。要分享設定或回報問題時，請保留 `browser-profile` 與控制金鑰在自己的電腦。工作台讀取和寫入設定需要桌面工作階段，供 OBS 使用的本機網址只顯示看板。

| 系統 | 資料目錄 |
| --- | --- |
| macOS | `~/Library/Application Support/Counterframe/studio-desktop-3.3/` |
| Windows | `%LOCALAPPDATA%\Counterframe\studio-desktop-3.3\` |

YouTube 公開 Data API 的訂閱數只保留三位有效數字。Counterframe 的個位數來自你能管理的頻道在 Studio 顯示的讀數，更新時機取決於平台。Studio 改版也可能影響讀取。YouTube 條款限制自動化存取，本專案尚未取得 YouTube 的書面許可，使用或散布前請確認適用條款。[Studio 訂閱數說明](https://support.google.com/youtube/answer/6051134?hl=zh-Hant) · [Data API 數字精度](https://developers.google.com/youtube/data/reference/rest/v3/channels#statistics.subscriberCount) · [YouTube 服務條款](https://www.youtube.com/t/terms)

## 從原始碼建置

如果你要在腳本中取得特定版本的成品，可用 ORAS 從 GitHub Packages 下載同一組桌面 ZIP、原始碼和校驗清單。請在空資料夾執行 `oras pull ghcr.io/howard20080703/counterframe:3.3.4`，再解壓縮對應平台的檔案。[ORAS 下載說明](https://oras.land/docs/how_to_guides/pushing_and_pulling/)

**macOS** 需要 Xcode Command Line Tools、python.org 的 universal2 Python 3.13、PyInstaller 6.22.0 和純 Python 版 fontTools 4.69.1。在專案根目錄執行以下指令可測試及建置桌面版。

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install pyinstaller==6.22.0
.venv/bin/python -m pip install 'https://files.pythonhosted.org/packages/43/ef/3575cacafe63d7d78b639e815bb3637cd0a66c6365efc5aed636a92cdb12/fonttools-4.69.1-py3-none-any.whl#sha256=20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835'
.venv/bin/python -B -m unittest discover -s tests
PYTHON="$PWD/.venv/bin/python" desktop/macos/build.sh
open release/3.3.4/Counterframe.app
```

**Windows x64 發行包** 使用 Python 3、Zig 0.14.1 和 curl 建置。建置腳本會驗證 Windows 可攜式 Python 和 fontTools 下載檔的 SHA-256。

```sh
python3 -B desktop/windows/build.py
```

## 授權

Counterframe 的程式與內建雙人圖示採 MIT 授權。隨附的 Python 執行環境、第三方元件、商標及自行選用的字型和圖片各依其授權條款。[MIT 授權全文](LICENSE)
