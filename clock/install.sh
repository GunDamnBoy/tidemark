#!/bin/bash
# 在設為台北時間的 Mac mini 上手動安裝。安裝本身不推送。
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
DIR="$HOME/Library/Application Support/tidemark-clock"
LABEL="com.kenny.tidemark-clock"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
if [ "$(date +%z)" != "+0800" ]; then
  echo "請先確認 Mac 使用台北時區" >&2
  exit 1
fi
mkdir -p "$DIR" "$HOME/Library/LaunchAgents"
cp "$SRC/trigger.sh" "$DIR/trigger.sh"
chmod +x "$DIR/trigger.sh"
[ -d "$DIR/repo/.git" ] || git clone -q --depth 1 --branch main git@github.com:GunDamnBoy/tidemark.git "$DIR/repo"
git -C "$DIR/repo" config user.name "tidemark-clock"
git -C "$DIR/repo" config user.email "tidemark-clock@users.noreply.github.com"
cat > "$PLIST" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$DIR/trigger.sh</string></array>
<key>StartCalendarInterval</key><dict>
<key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer>
</dict>
<key>StandardOutPath</key><string>$DIR/clock.log</string>
<key>StandardErrorPath</key><string>$DIR/clock.log</string>
</dict></plist>
P
plutil -lint "$PLIST"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "已設定每天台北 08:00 觸發"
