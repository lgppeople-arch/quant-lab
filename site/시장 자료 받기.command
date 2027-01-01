#!/bin/zsh
# Finder 에서 더블클릭하면 업종 히트맵과 실적 반응 지도의 자료를 받습니다. 처음 한 번만 하면 됩니다.
# 처음에는 30분쯤 걸릴 수 있습니다. 중간에 닫아도 다시 열면 이어서 받습니다. 그 뒤로는 사이트를 열 때 새 날짜만 받습니다.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if uv run --extra live investsite market; then
  rm -f out/site.html   # 다음에 사이트를 열 때 새 자료로 다시 만들게 한다
  echo "다 받았습니다. '사이트 열기'를 다시 열면 산업 화면의 업종 히트맵과 실적 반응에 나옵니다."
else
  echo "끝까지 받지 못했습니다. 위의 안내를 확인하고 다시 실행해 주세요."
fi
