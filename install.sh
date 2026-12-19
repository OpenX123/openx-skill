#!/bin/sh
set -eu
root=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
for py in python3 python python3.14 python3.13 python3.12 python3.11; do
    if command -v "$py" >/dev/null && "$py" -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
        exec "$py" -B -X utf8 "$root/scripts/setup.py" "$@"
    fi
done
echo 'OpenX 需要 Python 3.11 或更新版本。请安装后将 python3 加入 PATH。' >&2
exit 2
