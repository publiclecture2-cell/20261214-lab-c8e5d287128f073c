#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
mkdir -p assets/_studio assets/studio-assets
public=../newsroom-public
[[ -d "$public" ]] || public=../nyangsroom-public
cp -a "$public"/. assets/
cp ../source-watch/card-studio/{index.html,login.html,worker-admin.html,legacy.json} assets/_studio/
cp ../source-watch/card-studio/{editor.js,style.css,login.js} assets/studio-assets/
python3 - <<'PY'
from pathlib import Path
for p in Path('assets').rglob('*.html'):
    if '_studio' in p.parts:
        continue
    s=p.read_text()
    if 'class="reader-footer"' in s and 'href="/admin"' not in s:
        p.write_text(s.replace('</footer>', '<a href="/admin">관리자 ↗</a></footer>',1))
PY
