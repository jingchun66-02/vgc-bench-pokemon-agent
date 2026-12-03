#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"

usage() {
    echo "用法：./start.command [config | check | match | tournament]"
}

if [ "$#" -eq 0 ]; then
    while true; do
        printf '\nVGC-Bench 双打智能体\n'
        printf '%s\n' '1) 编辑密钥配置' '2) 检查平台和模型（会实际调用一次模型，使用 API 额度）' \
            '3) 等待测试对局' '4) 等待正式比赛' '0) 退出'
        read -r -p '选择 [0–4]：' selection || exit 0
        case "$selection" in
            1) action=config ;;
            2) action=check ;;
            3) action=match ;;
            4) action=tournament ;;
            0|q|Q) exit 0 ;;
            *) continue ;;
        esac
        /bin/bash ./start.command "$action" || echo "操作未完成，请查看上方提示。"
    done
fi

[ "$#" -eq 1 ] || { usage >&2; exit 2; }
case "$1" in
    -h|--help) usage; exit 0 ;;
    config)
        if [ ! -e .env ]; then (umask 077; cp -n .env.example .env); fi
        chmod 600 .env
        exec open -t .env
        ;;
    check|match|tournament) ;;
    *) usage >&2; exit 2 ;;
esac

python_ok() {
    "$1" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1
}

runtime=.venv/bin/python
if ! python_ok "$runtime"; then
    interpreter=
    for candidate in python3 python3.14 python3.13 python3.12 python3.11 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
        if python_ok "$candidate"; then interpreter=$candidate; break; fi
    done
    if [ -z "$interpreter" ]; then
        echo "需要 Python 3.11 或更新版本。安装后重新运行本脚本。" >&2
        exit 1
    fi
    "$interpreter" -m venv .venv
    python_ok "$runtime" || { echo "本目录的 .venv 无法运行 Python 3.11+。请移走旧 .venv 后重试。" >&2; exit 1; }
fi

if ! "$runtime" -c 'import dotenv, httpx; from mcp.client.streamable_http import streamablehttp_client' >/dev/null 2>&1; then
    echo "正在为本目录安装运行依赖……"
    "$runtime" -m ensurepip --upgrade >/dev/null
    "$runtime" -m pip install -e .
fi

"$runtime" - <<'PY'
import os
from dotenv import load_dotenv

load_dotenv(".env")
for name in ("ALTRUAGENT_OFFICIAL_AGENT_KEY", "OPENAI_API_KEY"):
    value = os.getenv(name, "").strip()
    if not value or value in {"eak_live_your_key_here", "eak_live_...", "sk-..."}:
        raise SystemExit(f"请运行 ./start.command config，在 .env 中填写 {name} 后重试。")
PY

if [ "$1" = check ]; then
    "$runtime" -m agent --check-tournament
    exec "$runtime" -m agent.check_model
fi
exec "$runtime" -m agent "--$1"
