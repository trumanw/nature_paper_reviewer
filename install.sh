#!/usr/bin/env bash
# Install the model-agnostic nature-paper-reviewer skill into any skill directory.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
TARGET=""
DEST=""
SCOPE="user"
WITH_SUBSKILLS=0
COPY=0

usage() {
  cat <<'EOF'
Usage: ./install.sh [--dest DIR | --target cursor|gemini|claude|codex|all] [--scope user|project] [--project DIR] [--with-subskills] [--copy]

The skill works with any large language model. These options only choose where to install it.

  --dest            Any skill directory used by your tool (overrides --scope and --project)
  --target          Preset skill directory (default: cursor)
  --scope           user = global home install; project = install inside a project (default: user)
  --project         Project root when --scope project (default: current directory)
  --with-subskills  Also expose each sub-skill at the top level, for tools that
                    do not discover nested skills (not needed for Cursor)
  --copy            Copy files instead of creating a symlink
EOF
}

PROJECT_DIR="$(pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dest)
      DEST="${2:-}"
      if [[ -z "$DEST" ]]; then echo "--dest requires a directory" >&2; exit 1; fi
      shift 2 ;;
    --target)
      TARGET="${2:-}"
      if [[ -z "$TARGET" ]]; then echo "--target requires a value" >&2; exit 1; fi
      shift 2 ;;
    --scope) SCOPE="${2:-}"; shift 2 ;;
    --project) PROJECT_DIR="${2:-}"; shift 2 ;;
    --with-subskills|--with-stages) WITH_SUBSKILLS=1; shift ;;
    --copy) COPY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 1 ;;
  esac
done

skill_home() {
  local host="$1"
  local base="$HOME"
  if [[ "$SCOPE" == "project" ]]; then
    base="$PROJECT_DIR"
  fi
  case "$host" in
    cursor) echo "$base/.cursor/skills" ;;
    gemini) echo "$base/.gemini/skills" ;;
    claude) echo "$base/.claude/skills" ;;
    codex) echo "$base/.agents/skills" ;;
    *) echo "Unknown preset: $host. Use --dest DIR for any other skill directory." >&2; exit 1 ;;
  esac
}

install_one() {
  local dest_root="$1"
  local name="$2"
  local src="$3"
  local created=0
  [[ -d "$dest_root" ]] || created=1
  mkdir -p "$dest_root"
  local dest="$dest_root/$name"
  local real_root
  real_root="$(cd "$dest_root" && pwd -P)"
  if [[ "$real_root/$name" == "$src" || "$src" == "$real_root/$name"/* ]]; then
    echo "Refusing to overwrite the source directory: $dest" >&2
    exit 1
  fi
  if [[ "$real_root/" == "$ROOT/"* ]]; then
    if [[ "$created" -eq 1 ]]; then rmdir "$dest_root" || true; fi
    echo "Destination cannot be inside the source directory: $dest_root" >&2
    exit 1
  fi
  if [[ -e "$dest" || -L "$dest" ]]; then
    rm -rf "$dest"
  fi
  if [[ "$COPY" -eq 1 ]]; then
    cp -R "$src" "$dest"
    rm -rf "$dest/.git"
    if [[ "$src" == "$ROOT" ]]; then rm -rf "$dest/dev" "$dest/tests"; fi
  else
    ln -s "$src" "$dest"
  fi
  echo "Installed $name -> $dest"
}

install_host() {
  local dest
  dest="$(skill_home "$1")"
  install_into "$dest"
}

install_into() {
  local dest="$1"
  install_one "$dest" "nature-paper-reviewer" "$ROOT"
  local legacy
  for legacy in nmi-stage1-auditor nmi-stage2-fit nmi-stage3-compliance nmi-stage4-blind; do
    if [[ -L "$dest/$legacy" ]]; then
      rm "$dest/$legacy"
      echo "Removed outdated link $dest/$legacy"
    elif [[ -e "$dest/$legacy" ]]; then
      echo "Warning: outdated install $dest/$legacy should be removed manually." >&2
    fi
  done
  if [[ "$WITH_SUBSKILLS" -eq 1 ]]; then
    local sub
    for sub in "$ROOT"/agents/*/; do
      sub="${sub%/}"
      [[ -f "$sub/SKILL.md" ]] || continue
      install_one "$dest" "$(basename "$sub")" "$sub"
    done
  fi
}

if [[ -n "$DEST" ]]; then
  if [[ -n "$TARGET" ]]; then
    echo "Use either --dest or --target, not both." >&2
    exit 1
  fi
  install_into "$DEST"
else
  case "${TARGET:-cursor}" in
    cursor|gemini|claude|codex) install_host "${TARGET:-cursor}" ;;
    all)
      install_host cursor
      install_host gemini
      install_host claude
      install_host codex
      ;;
    *) echo "Unknown preset: $TARGET. Use --dest DIR for any other skill directory." >&2; usage; exit 1 ;;
  esac
fi

echo
echo "Restart the host session so the skill list refreshes."
echo "Orchestrator: nature-paper-reviewer"
echo "Sub-skills:   $(cd "$ROOT/agents" && echo *)"
