#!/bin/zsh
# Finder 에서 더블클릭하면 투자 분석 화면이 열립니다. 이 창을 닫으면 꺼집니다.
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
exec uv run --extra live investsite serve
