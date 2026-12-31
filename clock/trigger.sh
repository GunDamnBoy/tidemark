#!/bin/bash
# 只在獨立的排程副本內推送 trigger。
set -eu
cd "$(dirname "$0")/repo"
export GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=20"
export TZ=Asia/Taipei
[ "$(git remote get-url origin)" = "git@github.com:GunDamnBoy/tidemark.git" ] || exit 1
for i in 1 2 3 4 5; do
  if git fetch -q --depth 1 origin main && git checkout -q --detach FETCH_HEAD \
     && test -f .github/workflows/update.yml && test -f trigger \
     && date "+%F %T" > trigger && git add trigger \
     && git commit -q -m "clock: $(date '+%F %H:%M')" -- trigger && git push -q origin HEAD:main; then
    echo "$(date '+%F %T') 已觸發（第 $i 次）"; exit 0
  fi
  echo "$(date '+%F %T') 第 $i 次失敗"
  if [ "$i" -lt 5 ]; then sleep 60; fi
done
echo "改由 GitHub 排程備援"
exit 1
