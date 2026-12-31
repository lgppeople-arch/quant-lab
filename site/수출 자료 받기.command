#!/bin/zsh
# Finder 에서 더블클릭하면 관세청 수출 자료를 받습니다. 한 달에 한 번, 16일 이후에 하면 됩니다.
# 처음에는 약 1만 번 나눠 받아 오래 걸립니다. 중간에 닫아도 다시 열면 이어서 받습니다.
cd "$(dirname "$0")/../export_map" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if uv run exportmap update; then
  rm -f ../site/out/site.html   # 다음에 사이트를 열 때 새 자료로 다시 만들게 한다
  echo "다 받았습니다. '사이트 열기'를 다시 열면 산업 화면에 나옵니다."
else
  echo "끝까지 받지 못했습니다. 위의 안내를 확인하고 다시 실행해 주세요."
fi
