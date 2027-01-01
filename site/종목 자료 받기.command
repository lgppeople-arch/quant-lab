#!/bin/zsh
# Finder 에서 더블클릭하면 종목 찾기에 쓸 전체 상장사의 재무 숫자를 받습니다. 분기 실적이 나온 뒤(4월 초, 5월, 8월, 11월 중순) 한 번이면 됩니다.
# 처음에는 30분쯤 걸립니다. 중간에 닫아도 다시 열면 한국 자료는 이어서 받습니다.
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if uv run --extra live investsite screen; then
  rm -f out/site.html   # 다음에 사이트를 열 때 새 자료로 다시 만들게 한다
  echo "다 받았습니다. '사이트 열기'를 다시 열면 종목 찾기에 나옵니다."
else
  echo "끝까지 받지 못했습니다. 위의 안내를 확인하고 다시 실행해 주세요."
fi
