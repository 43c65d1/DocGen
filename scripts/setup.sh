#!/usr/bin/env bash
# 一键装依赖：按默认索引执行 `uv sync --frozen`。
#
# 内置常用镜像与官方 PyPI 作为候选；个人代理不预置，需要时用 --proxy 指定。
#
# 用法：
#   bash scripts/setup.sh              # 装运行时依赖
#   bash scripts/setup.sh --dev        # 连开发工具（pytest/ruff/mypy）一起装
#   bash scripts/setup.sh --dev --index <URL> [--proxy <URL>]   # 指定源
#
# 同步一律带 `--frozen`：**不改写 uv.lock**。否则换源同步时 uv 会把锁文件里
# 500+ 处 URL 全部换成该源的地址，再提交就会把源带进仓库。
#
# `--frozen` 仍然按 --index 下载，只是不动锁文件。
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

extra=""
index=""
proxy=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dev) extra="--extra dev"; shift ;;
    --index) index="${2:-}"; shift 2 ;;
    --proxy) proxy="${2:-}"; shift 2 ;;
    *) echo "未知参数：$1" >&2; exit 2 ;;
  esac
done

UV="${UV:-uv}"
if ! command -v "$UV" >/dev/null 2>&1; then
  echo "找不到 uv。请先安装：" >&2
  echo "  Windows:     powershell -c \"irm https://astral.sh/uv/install.ps1 | iex\"" >&2
  echo "  macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  echo "（不想用 uv 也可以： python -m venv .venv && pip install -e \".[dev]\" -i <可用镜像>）" >&2
  exit 1
fi

# 手动指定时只试一次
if [ -n "$index" ] || [ -n "$proxy" ]; then
  echo "按指定来源同步（index=${index:-默认} proxy=${proxy:-无}）"
  if [ -n "$proxy" ]; then
    UV_HTTP_TIMEOUT=60 UV_DEFAULT_INDEX="${index:-https://pypi.org/simple}" \
      http_proxy="$proxy" https_proxy="$proxy" "$UV" sync --frozen $extra
  else
    UV_HTTP_TIMEOUT=60 UV_DEFAULT_INDEX="${index:-https://pypi.org/simple}" \
      "$UV" sync --frozen $extra
  fi
  rc=$?
  [ $rc -eq 0 ] && echo "✅ 完成" && exit 0
  echo "❌ 指定来源失败" >&2; exit $rc
fi

# 内置镜像与官方 PyPI 候选；逐个真实同步，成功即停。
try() {
  local label="$1" idx="$2"
  printf '→ %s ... ' "$label"
  if UV_HTTP_TIMEOUT=20 UV_DEFAULT_INDEX="$idx" "$UV" sync --frozen $extra >/tmp/docgen-setup.log 2>&1; then
    echo "成功"
    echo
    echo "✅ 依赖已装好（来源：$label）"
    echo "   验证： $UV run docgen --help"
    return 0
  fi
  echo "不可用"
  return 1
}

for candidate in \
  "清华镜像|https://pypi.tuna.tsinghua.edu.cn/simple" \
  "阿里云镜像|https://mirrors.aliyun.com/pypi/simple" \
  "PyPI|https://pypi.org/simple"
do
  IFS='|' read -r label idx <<< "$candidate"
  try "$label" "$idx" && exit 0
done

echo
echo "❌ 内置候选都失败了。" >&2
echo "   - 完整日志：/tmp/docgen-setup.log" >&2
echo "   - 指定可用源后重试：" >&2
echo "       bash scripts/setup.sh $extra --index <索引URL> [--proxy <代理URL>]" >&2
exit 1
