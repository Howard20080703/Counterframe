'use strict';

// Keep the source language in the markup so the workspace stays readable before scripts load.
const CounterframeLocale = (() => {
  const english = new Map(Object.entries({
    'Counterframe · 直播工作台': 'Counterframe · Live workspace',
    '正在連線本機': 'Connecting',
    '直播工作台': 'Live workspace',
    '選擇看板': 'Choose board',
    '請先儲存草稿，再切換看板。': 'Save your draft before switching boards.',
    '使用 Instagram 創作者或商業帳號的 Meta 存取權杖，讀取完整追蹤人數。': 'Connect an Instagram creator or business account with a Meta access token to read its full follower count.',
    '權杖來源': 'Token type',
    '使用具備 instagram_business_basic 的 Instagram 權杖。': 'Use an Instagram token with instagram_business_basic.',
    '使用具備 instagram_basic、pages_read_engagement 的 Facebook 權杖。': 'Use a Facebook token with instagram_basic and pages_read_engagement.',
    'Instagram 專業帳號 ID': 'Instagram professional account ID',
    'Meta 存取權杖': 'Meta access token',
    '權杖只用於本次連線。背景服務結束後需重新輸入。': 'The token lasts for this session. Enter it again after the background service quits.',
    'Meta 官方設定說明': 'Meta setup guide',
    '連接 Instagram': 'Connect Instagram',
    '中斷 Instagram 連線': 'Disconnect Instagram',
    '權杖已失效，請重新連接。': 'The token has expired or is invalid. Reconnect your account.',
    '請確認權杖權限及 Instagram 專業帳號 ID。': 'Check the token permissions and Instagram professional account ID.',
    'Meta 已限制查詢頻率，稍後會自動重試。': 'Meta is limiting requests. Counterframe will retry automatically.',
    '暫時無法連到 Meta，稍後會自動重試。': 'Meta is unavailable. Counterframe will retry automatically.',
    'Meta 尚未回傳完整的追蹤人數。': 'Meta has not returned a full follower count yet.',
    '尚未連接 Instagram': 'Instagram is not connected',
    '正在向 Meta 讀取追蹤人數…': 'Reading the follower count from Meta…',
    '已連接 Instagram': 'Instagram connected',
    '正在等候 Meta 更新讀數。': 'Waiting for a fresh reading from Meta.',
    'Instagram 追蹤人數': 'Instagram followers',
    '上次成功查詢': 'Last successful check',
    '請確認登入類型、權杖及 Instagram 帳號 ID。': 'Check the token type, token and Instagram account ID.',
    '請重新載入 Instagram 連線狀態。': 'Reload the current Instagram connection status.',
    '請從桌面程式開啟工作台。': 'Open the desktop app to use this workspace.',
    '工作台設定': 'Workspace settings',
    '設定': 'Settings',
    '數字來源': 'Count source',
    '看板外觀': 'Board style',
    '透明與陰影': 'Opacity and shadow',
    '看板不透明度': 'Board opacity',
    '背景不透明度': 'Background opacity',
    '數字陰影深淺': 'Digit shadow strength',
    '偏好設定': 'Preferences',
    '關閉偏好設定': 'Close preferences',
    '工作台外觀': 'Workspace theme',
    '跟隨系統': 'System',
    '淺色': 'Light',
    '深色': 'Dark',
    '工作台配色只套用在這個視窗。': 'The workspace theme applies only to this window.',
    '介面語言': 'Interface language',
    '語言和外觀會自動儲存在這台電腦。': 'Your language and theme are saved automatically on this computer.',
    '偏好設定已儲存。': 'Preferences saved.',
    '正在儲存偏好設定…': 'Saving preferences…',
    '儲存頻道後，Counterframe 會在背景開啟 Studio 並讀取訂閱數。首次使用請登入可管理該頻道的 Google 帳戶。': 'Save your channel to read its Studio count in the background. On first use, sign in to a Google account that manages the channel.',
    '設定 YouTube 頻道': 'Set up channel',
    '登入 Google 帳戶': 'Sign in to Google',
    '停止讀取': 'Stop reading',
    '設定頻道': 'Channel settings',
    'YouTube 頻道網址、@代稱或頻道 ID': 'YouTube channel URL, @handle or channel ID',
    'youtube.com/@頻道名稱': 'youtube.com/@channel',
    '儲存並連接': 'Save and connect',
    '清除頻道': 'Clear channel',
    '載入最新頻道': 'Load saved channel',
    '手動輸入訂閱數': 'Enter a count manually',
    '完整訂閱數': 'Subscriber count',
    '例如 10,362': 'e.g. 10,362',
    '套用手動數字': 'Use this count',
    '隱藏數字': 'Hide count',
    '看板樣式': 'Board preset',
    '透明浮字': 'Transparent',
    '深色名牌': 'Dark plate',
    '經典綠幕': 'Green screen',
    '數字': 'Digits',
    '本機字體': 'Local font',
    '系統預設字體': 'System font',
    '字體預覽': 'Typeface sample',
    '字級（px）': 'Font size (px)',
    '字重': 'Font weight',
    '字重與字樣': 'Weight and style',
    '可變字重': 'Variable weight',
    '正體': 'Upright',
    '斜體': 'Italic',
    '適應 OBS 來源尺寸': 'Fit to OBS source',
    '看板標題': 'Board title',
    '標題顯示': 'Title visibility',
    '跟隨樣式（僅深色名牌）': 'Follow style (nameplate only)',
    '所有樣式都顯示': 'Show on all styles',
    '隱藏標題': 'Hide title',
    '標題文字': 'Title text',
    '相對字級（%）': 'Size relative to count (%)',
    '標題字體': 'Title font',
    '跟隨數字字體': 'Use count font',
    '標題限 80 個字，請使用單行可見文字。': 'Use up to 80 characters of single-line text for the title.',
    '無法載入標題字體，已使用備用字體。': 'The title font could not load. A fallback font is in use.',
    '標題目前已隱藏。選「所有樣式都顯示」即可預覽。': 'The title is hidden. Choose “Show on all styles” to preview it.',
    '保留字級，超出時縮小': 'Keep font size, shrink to fit',
    '等比填滿來源': 'Scale to fit',
    '看板會在 OBS 來源內水平與垂直置中。': 'The board is centered horizontally and vertically inside the OBS source.',
    '字色與描邊': 'Text and outline',
    '文字填色': 'Text fill',
    '單色': 'Solid',
    '雙色漸層': 'Two-color gradient',
    '字色': 'Text color',
    '漸層終點色': 'Gradient end color',
    '漸層方向（°）': 'Gradient angle (°)',
    '描邊（px）': 'Outline width (px)',
    '描邊色': 'Outline color',
    '背景、外框與圖示': 'Background, border and icon',
    '背景填色': 'Background fill',
    '底色': 'Background color',
    '透明浮字保留背景透明。可切換名牌或綠幕來設定底色。': 'Choose Dark plate or Green screen to set a background color.',
    '框寬（px）': 'Border width (px)',
    '框色': 'Border color',
    '訂閱者圖示': 'Subscriber icon',
    '內建雙人圖示': 'Two-person icon',
    '自選圖片': 'Custom image',
    '無圖示': 'No icon',
    '圖示檔案（PNG、JPEG、WebP，最大 256 KiB）': 'Icon file (PNG, JPEG or WebP, up to 256 KiB)',
    '數字跳轉動畫': 'Count animation',
    '數字變動時': 'Transition',
    '逐位滾動': 'Roll digits',
    '逐位淡化': 'Fade digits',
    '直接切換': 'Instant',
    '時長（毫秒）': 'Duration (ms)',
    '試播進位與退位': 'Preview count up and down',
    '動畫樣本': 'Animation sample',
    '套用到看板': 'Apply to board',
    '載入最新外觀': 'Load saved style',
    '看板預覽': 'Board preview',
    '編輯標題': 'Edit title',
    '連線中': 'Connecting',
    '正在連接本機服務…': 'Connecting to the local service…',
    'OBS 瀏覽器來源': 'OBS browser source',
    '在 OBS 新增「瀏覽器」來源並貼上網址。尺寸可沿用目前設定，看板會配合來源範圍等比例顯示。OBS 持續載入看板時，可關閉 Counterframe 工作台。': 'Add a Browser source in OBS and paste this URL. Keep your source dimensions. The board scales to fit and stays active while OBS has it open.',
    'OBS 瀏覽器來源網址': 'OBS browser source URL',
    '複製網址': 'Copy URL',
    '開啟看板': 'Open board',
    '（已儲存）': ' (saved)',
    '數字需補字': 'Fallback digits',
    ' · 數字需補字': ' · Fallback digits',
    '支援「訂閱人數」的字體': 'Fonts with Chinese label glyphs',
    '其他本機字體': 'Other local fonts',
    '此字型在預覽中無法載入。請改選可顯示的字體，或確認其嵌入權限。': 'This font could not load in the preview. Choose another font or check its embedding permissions.',
    '本機字體清單中找不到已儲存的字體，可重新選取。': 'The saved font is no longer available. Choose a font installed on this computer.',
    '部分數字字形會由備用字體補上。': 'A fallback font will supply missing digits.',
    '部分「訂閱人數」字形會由備用字體補上。': 'A fallback font will supply missing Chinese label characters.',
    '部分數字與「訂閱人數」字形會由備用字體補上。': 'A fallback font will supply missing digits and Chinese label characters.',
    '尚未套用': 'Unapplied changes',
    '正在預覽草稿，套用後會更新 OBS。': 'Previewing changes. Apply them to update OBS.',
    '無法連線本機服務，請確認 Counterframe 正在執行後重試。': 'Could not reach the local service. Check that Counterframe is running, then try again.',
    '頻道已儲存到本機工作台。': 'Channel saved on this computer.',
    '已清除頻道。': 'Channel cleared.',
    '正在查詢 YouTube 頻道代稱…': 'Looking up the YouTube handle…',
    'YouTube 未回傳有效頻道 ID。': 'YouTube did not return a valid channel ID.',
    '正在更新…': 'Updating…',
    '已隱藏看板數字。': 'Count hidden.',
    '已複製網址。': 'URL copied.',
    '已選取網址，請使用系統複製快捷鍵。': 'URL selected. Use your keyboard shortcut to copy it.',
    '正在啟動背景瀏覽器…': 'Starting the background browser…',
    '正在等候 Studio 提供這個頻道的完整讀數。如果持續等候，請確認登入的 Google 帳戶有頻道權限。': 'Waiting for Studio’s full count. If it takes a while, check whether the signed-in Google account manages this channel.',
    '背景瀏覽器需要登入。按「登入 Google 帳戶」會開啟 Google 登入視窗。': 'Sign in to the background browser. Choose “Sign in to Google” to open the Google sign-in window.',
    '已登入，開始背景讀取': 'I’m signed in — start reading',
    '正在開啟 Google 帳戶選擇視窗…': 'Opening the Google account chooser…',
    '請在 Google 完成驗證，再回來按「已登入，開始背景讀取」。Counterframe 會關閉專用登入瀏覽器並接回 Studio。': 'Finish signing in with Google, then return here and choose “I’m signed in — start reading”. Counterframe will close its sign-in browser and connect to Studio in the background.',
    '正在關閉專用登入瀏覽器，稍後會從背景連接 Studio。': 'Closing the dedicated sign-in browser. Studio will connect in the background.',
    '請回到 Counterframe 專用的 Google 登入視窗，按 ⌘Q 結束該瀏覽器。關閉後會自動接回 Studio。': 'Return to the dedicated Google sign-in window and press ⌘Q to quit that browser. Counterframe will reconnect to Studio.',
    '請關閉 Counterframe 專用的 Google 登入瀏覽器。關閉後會自動接回 Studio。': 'Close the dedicated Google sign-in browser. Counterframe will reconnect to Studio.',
    '請在 Google 完成登入後返回': 'Return here after signing in with Google',
    '正在接回背景讀取': 'Connecting in the background',
    '等候專用登入瀏覽器關閉': 'Waiting for the sign-in browser to close',
    'Studio 要求 Google 驗證': 'Studio requests Google verification',
    '目前沒有等待完成的登入。': 'There is no sign-in waiting to finish.',
    '需要驗證': 'Verification required',
    '開啟登入': 'Opening sign-in',
    '登入視窗已開啟': 'Sign-in window open',
    '連接中': 'Connecting',
    '等候關閉登入視窗': 'Waiting for close',
    '請先安裝 Google Chrome 或 Microsoft Edge，然後按「重新連接」。': 'Install Google Chrome or Microsoft Edge, then choose Reconnect.',
    '正在背景讀取你的 YouTube Studio 完整訂閱數。': 'Reading your full YouTube Studio count in the background.',
    '工作室的數字正在變動，等待顯示穩定。': 'Studio’s count is changing. Waiting for the next stable reading.',
    '背景讀取中斷。請重新連接，或登入可管理這個頻道的 Google 帳戶。': 'Background reading stopped. Reconnect, or sign in with a Google account that manages this channel.',
    '重新連接': 'Reconnect',
    '開始背景讀取': 'Start background reading',
    '正在處理連線…': 'Connecting…',
    'Studio 即時讀數': 'Studio live',
    '手動數字': 'Manual count',
    '等待 Studio 確認最新讀數。': 'Waiting for Studio to confirm the latest count.',
    '與 OBS 看板同步。': 'In sync with the OBS board.',
    '手動模式，數字會維持到下次輸入。': 'Manual mode. This count stays until you enter another.',
    '本機服務未連線': 'Local service offline',
    '等候 Google 帳戶登入': 'Waiting for Google sign-in',
    '等候安裝瀏覽器': 'Browser installation required',
    '暫時讀不到即時訂閱數': 'Live count unavailable',
    '等候 Studio 即時讀數': 'Waiting for Studio’s live count',
    '尚未連接數字來源': 'No count source connected',
    '離線': 'Offline',
    '等候讀數': 'Waiting for count',
    '工作台會自動重新連線。': 'The workspace will reconnect automatically.',
    '取得數字後會同步顯示於 OBS。': 'The count will appear in OBS as soon as it is available.',
    '本機服務已連線': 'Local service connected',
    '請選擇 256 KiB 以內的 PNG、JPEG 或 WebP。': 'Choose a PNG, JPEG or WebP image up to 256 KiB.',
    '無法讀取圖示，請重新選擇圖片。': 'Could not read this icon. Choose an image again.',
    '請先選擇圖示檔案。': 'Choose an icon file first.',
    '外觀已套用到本機看板。': 'Style applied to the local board.',
    '另一個工作台已更新外觀。載入最新外觀會取代這裡的草稿。': 'Another workspace updated the style. Loading the saved style will replace this draft.',
    '另一個工作台已更新頻道。載入最新頻道會取代這裡的輸入。': 'Another workspace updated the channel. Loading the saved channel will replace this entry.',
    '已載入最新外觀。': 'Saved style loaded.',
    '已載入最新頻道。': 'Saved channel loaded.',
    '請開啟本機工作台': 'Open the desktop workspace',
    '暫時無法取得字體清單，可沿用目前字體。': 'The font list is unavailable. You can keep your current font.',
    '另一個工作台已更新來源。請核對目前的看板後再操作。': 'Another workspace changed the count source. Review the current board and try again.',
    '請貼上完整整數，例如 10,362。': 'Enter the full count as a whole number, for example 10,362.',
    '請先在工作台設定頻道。': 'Set up your channel in the workspace first.',
    '無法啟動訂閱數讀取工具。': 'Could not start the subscriber count reader.',
    '目前無需開啟登入視窗。': 'Sign-in is not required right now.',
    '無法啟動背景讀取。請確認此電腦已安裝 Chrome 或 Edge。': 'Could not start background reading. Check that Chrome or Edge is installed.',
    '請重新整理工作台以載入最新設定。': 'Refresh the workspace to load the latest settings.',
    '另一個工作台已更新設定。請先載入最新設定。': 'Another workspace changed the settings. Load the latest settings first.',
    '無法儲存本機設定。': 'Could not save settings on this computer.',
    '請貼上 YouTube 頻道網址、@帳號代碼或 UC 開頭的頻道 ID。': 'Enter a YouTube channel URL, @handle or channel ID starting with UC.',
    'YouTube 顯示瀏覽器相容性頁面，背景讀取暫時無法取得訂閱數。即使已登入，也可能遇到此限制。': 'YouTube opened its browser compatibility page. Background reading cannot get a subscriber count, even with a signed-in account.',
    'YouTube 未提供背景讀數': 'YouTube did not provide a background count',
    'YouTube 找不到這個頻道，請確認 @帳號代碼。': 'YouTube could not find this channel. Check the @handle.',
    '目前無法向 YouTube 確認帳號代碼。請稍後重試，或貼上 UC 開頭的頻道 ID。': 'YouTube could not verify the handle. Try again later, or enter the channel ID starting with UC.'
  }));

  const formats = [
    [/^我的頻道　(.+)$/u, name => 'My channel · ' + name],
    [/^上次手動更新於 (.+)。$/u, time => 'Last manual update at ' + time + '.'],
    [/^本機服務回傳 HTTP (\d+)。請檢查輸入後重試。$/u, code => 'Local service returned HTTP ' + code + '. Check your input and try again.'],
    [/^此工作台使用連接埠 (\d+)。要在 OBS 使用這個看板，請複製下方網址。$/u, port => 'This workspace uses port ' + port + '. Copy the URL below for OBS.']
  ];
  let locale = 'zh-Hant';
  const staticText = [];
  const attributes = [];
  const dynamic = new Map();

  function text(source) {
    if (locale !== 'en' || typeof source !== 'string') return source;
    if (english.has(source)) return english.get(source);
    for (const [pattern, translate] of formats) {
      const match = source.match(pattern);
      if (match) return translate(match[1]);
    }
    return source;
  }

  // Capture only authored UI copy once. User-entered text, font names and the
  // broadcast preview remain in their original language on subsequent switches.
  const walker = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const source = node.data.trim();
    if (english.has(source) && !node.parentElement.closest('#fontSample,#previewBoard,#motionBoard,script,style')) {
      staticText.push([node, source]);
    }
  }
  for (const node of document.querySelectorAll('[aria-label],[title],[placeholder]')) {
    for (const attr of ['aria-label','title','placeholder']) {
      const source = node.getAttribute(attr);
      if (english.has(source)) attributes.push([node, attr, source]);
    }
  }

  function write(node, source) {
    dynamic.set(node, source);
    const display = text(source);
    if (node.textContent !== display) node.textContent = display;
  }

  function apply(language) {
    const system = navigator.languages?.length ? navigator.languages : [navigator.language];
    const supported = system.find(tag => /^(en|zh)(-|$)/i.test(tag)) || 'en';
    const next = language === 'en' || language === 'zh-Hant'
      ? language : /^zh(?:-|$)/i.test(supported) ? 'zh-Hant' : 'en';
    const changed = next !== locale;
    locale = next;
    document.documentElement.lang = locale;
    if (changed) {
      for (const [node, source] of staticText) {
        if (node.isConnected) node.data = node.data.replace(node.data.trim(), text(source));
      }
      for (const [node, attr, source] of attributes) node.setAttribute(attr, text(source));
      for (const [node, source] of dynamic) {
        if (node.isConnected) write(node, source);
        else dynamic.delete(node);
      }
    }
    return changed;
  }

  return Object.freeze({apply, text, write, get locale() { return locale; }});
})();
