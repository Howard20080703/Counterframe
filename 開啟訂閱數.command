#!/bin/zsh
cd -- "${0:a:h}" || exit 1
if [[ -d release/3.3.4/Counterframe.app ]]; then
    exec /usr/bin/open release/3.3.4/Counterframe.app
fi
print '請先依 README 建置 macOS 桌面版，或解壓縮 Counterframe-macOS.zip 並雙擊其中的 App。'
read -k 1 '?按任意鍵結束。'
