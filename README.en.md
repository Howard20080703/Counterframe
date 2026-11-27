# Counterframe

[繁體中文](README.md) · **English**

Put your YouTube subscriber count and Instagram follower count into OBS. Counterframe runs on your streaming computer and gives each platform its own browser source. You can show both in one scene, use different fonts and styles, and see changes down to the last digit when the platform updates.

## Download

| Platform | Download | Open after extracting |
| --- | --- | --- |
| macOS 13 or later · Apple silicon and Intel | [Download for macOS](https://github.com/Howard20080703/Counterframe/releases/latest/download/Counterframe-macOS.zip) | Open **Counterframe.app**. Keep **Counterframe 背景啟動.app** in the same folder. |
| Windows 10 or 11 · x64 | [Download for Windows](https://github.com/Howard20080703/Counterframe/releases/latest/download/Counterframe-Windows-x64.zip) | Extract the entire ZIP and open **Counterframe.exe**. Keep the accompanying files together. |

Find version notes, checksums and source on the [latest release page](https://github.com/Howard20080703/Counterframe/releases/latest). The macOS build uses an ad-hoc signature. The Windows build is unsigned.

To verify a download, run `shasum -a 256 Counterframe-macOS.zip` on macOS or `Get-FileHash .\Counterframe-Windows-x64.zip -Algorithm SHA256` in Windows PowerShell. Compare the result with the matching filename in the release’s `SHA256SUMS`.

Windows uses Microsoft Edge or Google Chrome to display the workspace. YouTube background reading requires one of these browsers on either platform.

![Counterframe’s English workspace with board style controls and a sample count in the preview](docs/images/workspace-en.png)

*The screenshots use example counts.*

## Connect YouTube

1. Install Google Chrome or Microsoft Edge. Open Counterframe and choose **YouTube → Count source → Set up channel**.
2. Paste your channel URL, `@handle` or channel ID beginning with `UC`. Handles in other scripts and URL-encoded links are supported. Choose **Save and connect**.
3. On first use, choose **Sign in to Google**. Complete Google’s sign-in and any two-step verification in the window that opens. Use an account that manages the channel, then return to Counterframe and choose **I’m signed in — start reading**.
4. Look for **Studio live** above the preview. Counterframe now reads the full count from Studio in the background. OBS needs only the local board URL.

![YouTube Count source in the English Counterframe workspace](docs/images/source-en.png)

To try a layout before signing in, use **Enter a count manually → Use this count**. For a later stream with a saved channel and valid session, launch **Counterframe 背景啟動.app** on macOS or **Counterframe-Background.exe** on Windows to start the reader in the background.

## Connect Instagram

Select **Instagram → Count source**. You’ll need a Meta access token for an Instagram **Creator or Business** account. Choose the login method that issued the token.

| Login method | What to enter |
| --- | --- |
| Instagram Login | An Instagram token with `instagram_business_basic`. [Meta’s Instagram Login guide](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login) |
| Facebook Login | A Facebook token with `instagram_basic` and `pages_read_engagement`, plus the numeric Instagram professional account ID. [Meta’s Facebook Login guide](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login) |

Choose **Connect Instagram**. The workspace and OBS share one read of Meta’s `followers_count`, normally about every 20 seconds. Meta controls when the number changes, and rate limits can lengthen that interval. The token stays in memory for this session. Reconnect when the local service restarts.

## Add the board to OBS

1. In Counterframe, choose your platform. Under the preview, expand **OBS browser source** and click **Copy URL**.
2. In OBS on the same computer, choose **Sources → + → Browser**. Leave **Local file** off and paste the URL. Repeat with a second Browser source to show both platforms.
3. Position the source in your scene. The board centers itself vertically and horizontally inside the source. Under **Board style → Fit to OBS source**, choose **Keep font size, shrink to fit** or **Scale to fit**.

The usual URLs are `http://127.0.0.1:5091/board` for YouTube and `http://127.0.0.1:5091/board/instagram` for Instagram. Use the URL displayed in your workspace if Counterframe selects another port. You can close the workspace while OBS keeps the source loaded. [OBS Browser Source guide](https://obsproject.com/kb/browser-source)

## Style your board

Choose **Board style** for the platform you want to edit. Drag a control to see the change against the preview’s checkerboard. Click **Apply to board** when you want it to appear in OBS.

| Control | What it changes |
| --- | --- |
| **Opacity and shadow** | **Board opacity** fades everything together. With **Dark plate** or **Green screen**, lower **Background opacity** to let the scene show through while the count stays legible. **Digit shadow strength** adjusts the digits and built-in icon from 0% to 100%. |
| **Digits and title** | Select an installed font, an available weight or a supported variable weight. Use the digit sample to check the font. **Edit title** under the preview lets you type your own label and choose its font, size and visibility. |
| **Text, background and border** | Choose solid colors or two-color gradients, set the gradient angle, and adjust outlines and borders. Use the built-in icon, hide it, or choose a PNG, JPEG or WebP up to 256 KiB. |
| **Count animation** | Roll or fade changed digits over 100–1,200 ms, or choose **Instant**. Use **Preview count up and down** to see a carry and a borrow. The board honors the system’s reduced-motion setting. |

Open **Preferences** in the top-right corner to change the workspace language or light/dark theme.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| You signed in but the preview is waiting | Sign in from Counterframe’s dedicated Google window with a channel manager account. Return to the app, choose **I’m signed in — start reading**, and verify the channel in **Channel settings**. |
| OBS is blank | Confirm the workspace shows a current reading and **Board opacity** is above 0%. Copy the URL again from the correct platform. A board with no usable reading is transparent. |
| The preview changed but OBS still shows the old style | Click **Apply to board**. After upgrading Counterframe, open the OBS Browser source properties and click **Refresh cache of current page** once. |
| A new font is missing or some digits look different | Restart the local service after installing a font. Check the typeface sample for missing glyphs and choose a face that includes the digits or title characters you use. |
| Instagram reports a permission or token error | Check the token’s login method and permissions. For Facebook Login, check the numeric Instagram account ID. Use a fresh token if the old one expired. |

## Privacy and platform limits

Counterframe serves its boards on the loopback interface of your computer. YouTube sign-in uses a separate local browser profile. Instagram credentials and active counts stay in service memory. Styles and saved channel settings use `~/Library/Application Support/Counterframe/studio-desktop-3.3/` on macOS and `%LOCALAPPDATA%\Counterframe\studio-desktop-3.3\` on Windows. Keep the `browser-profile` folder private when sharing support files.

YouTube Studio can update by more than one subscriber at a time. The public Data API rounds subscriber counts down to three significant figures. Counterframe reads the Studio page, so a change to that page can interrupt the reader. YouTube restricts automated access in its terms, and the project has no written permission from YouTube. [Studio live counts](https://support.google.com/youtube/answer/6051134?hl=en) · [Data API count precision](https://developers.google.com/youtube/data/reference/rest/v3/channels#statistics.subscriberCount) · [YouTube Terms of Service](https://www.youtube.com/static?template=terms)

## Build and test

For scripts that use GitHub Packages, run `oras pull ghcr.io/howard20080703/counterframe:3.3.4` in an empty directory to retrieve the two desktop ZIPs, source ZIP and checksum file. Extract the app for your platform. [ORAS download guide](https://oras.land/docs/how_to_guides/pushing_and_pulling/)

For macOS, install Xcode Command Line Tools and a universal2 build of Python 3.13 from python.org. Run these commands from the repository root.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install pyinstaller==6.22.0
.venv/bin/python -m pip install 'https://files.pythonhosted.org/packages/43/ef/3575cacafe63d7d78b639e815bb3637cd0a66c6365efc5aed636a92cdb12/fonttools-4.69.1-py3-none-any.whl#sha256=20e9dfac71694d9eeae48bb53c877bdf43b914794d69a769940728a1929cc835'
PYTHON="$PWD/.venv/bin/python" desktop/macos/build.sh
```

To build the Windows x64 ZIP, install Python 3, Zig 0.14.1 and curl, then run `python3 -B desktop/windows/build.py`. The script verifies the downloaded Python runtime and fontTools wheel. Run the service tests with `python3 -B -m unittest discover -s tests` in an environment with fontTools installed.

Counterframe and its built-in people icon use the MIT License. Third-party runtimes, fonts, images and trademarks remain subject to their respective terms. [License](LICENSE)
