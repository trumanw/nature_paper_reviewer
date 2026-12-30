#!/usr/bin/env bash
# Install nature-paper-reviewer as an Agent Skill for Cursor, Claude Code, or Codex.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="cursor"
SCOPE="user"
WITH_STAGES=0
COPY=0

usage() {
  cat <<'EOF'
Usage: ./install.sh [--target cursor|claude|codex|all] [--scope user|project] [--project DIR] [--with-stages] [--copy]

  --target       Host skill directory (default: cursor)
  --scope        user = global home install; project = <project>/.cursor/skills (default: user)
  --project      Project root when --scope project (default: current directory)
  --with-stages  Also expose the four stage agents as standalone skills
  --copy         Copy files instead of creating a symlink
EOF
}

PROJECT_DIR="$(pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) TARGET="${2:-}"; shift 2 ;;
    --scope) SCOPE="${2:-}"; shift 2 ;;
    --project) PROJECT_DIR="${2:-}"; shift 2 ;;
    --with-stages) WITH_STAGES=1; shift ;;
    --copy) COPY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 1 ;;
  esac
done

skill_home() {
  local host="$1"
  if [[ "$SCOPE" == "project" ]]; then
    case "$host" in
      cursor) echo "$PROJECT_DIR/.cursor/skills" ;;
      claude) echo "$PROJECT_DIR/.claude/skills" ;;
      codex) echo "$PROJECT_DIR/.agents/skills" ;;
      *) echo "Unsupported target: $host" >&2; exit 1 ;;
    esac
  else
    case "$host" in
      cursor) echo "$HOME/.cursor/skills" ;;
      claude) echo "$HOME/.claude/skills" ;;
      codex) echo "$HOME/.agents/skills" ;;
      *) echo "Unsupported target: $host" >&2; exit 1 ;;
    esac
  fi
}

install_one() {
  local dest_root="$1"
  local name="$2"
  local src="$3"
  mkdir -p "$dest_root"
  local dest="$dest_root/$name"
  if [[ -e "$dest" || -L "$dest" ]]; then
    rm -rf "$dest"
  fi
  if [[ "$COPY" -eq 1 ]]; then
    cp -R "$src" "$dest"
  else
    ln -s "$src" "$dest"
  fi
  echo "Installed $name -> $dest"
}

install_host() {
  local host="$1"
  local dest
  dest="$(skill_home "$host")"
  install_one "$dest" "nature-paper-reviewer" "$ROOT"
  if [[ "$WITH_STAGES" -eq 1 ]]; then
    install_one "$dest" "nmi-stage1-auditor" "$ROOT/agents/01-rigor-code-auditor"
    install_one "$dest" "nmi-stage2-fit" "$ROOT/agents/02-nmi-fit-advocate"
    install_one "$dest" "nmi-stage3-compliance" "$ROOT/agents/03-nmi-compliance-editor"
    install_one "$dest" "nmi-stage4-blind" "$ROOT/agents/04-final-blind-committee"
  fi
}

case "$TARGET" in
  cursor|claude|codex) install_host "$TARGET" ;;
  all)
    install_host cursor
    install_host claude
    install_host codex
    ;;
  *) echo "Unsupported target: $TARGET" >&2; usage; exit 1 ;;
esac

echo
echo "Restart the host session so the skill list refreshes."
echo "Full funnel:  /nature-paper-reviewer  review the manuscript for NMI"
if [[ "$WITH_STAGES" -eq 1 ]]; then
  echo "Single stage: /nmi-stage1-auditor | /nmi-stage2-fit | /nmi-stage3-compliance | /nmi-stage4-blind"
fi
