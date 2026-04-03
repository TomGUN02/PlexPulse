#!/usr/bin/env bash
# Prepare a version tag after you have bumped version files and committed.
# The AppImage is built on GitHub Actions when the tag is pushed (not by this script).
set -euo pipefail

PUSH=0
while [[ "${1:-}" == -* ]]; do
  case "$1" in
    --push) PUSH=1 ;;
    -h|--help)
      echo "Usage: $0 [--push] X.Y.Z"
      echo "  X.Y.Z   Semantic version without leading v (must match pyproject.toml)."
      echo "  --push  Push current branch and the new tag to origin."
      echo ""
      echo "Before running:"
      echo "  1. Add ## [X.Y.Z] to CHANGELOG.md"
      echo "  2. Set version = \"X.Y.Z\" in pyproject.toml"
      echo "  3. Add <release version=\"X.Y.Z\" date=\"YYYY-MM-DD\"/> in metainfo.xml"
      echo "  4. Commit everything; working tree must be clean"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
  shift
done

VERSION="${1:?Usage: $0 [--push] X.Y.Z (try --help)}"
[[ "$VERSION" == v* ]] && { echo "Use X.Y.Z without the v prefix." >&2; exit 1; }

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! grep -qE "^version = \"$VERSION\"" pyproject.toml; then
  echo "pyproject.toml must contain exactly: version = \"$VERSION\"" >&2
  exit 1
fi

if ! grep -qF "## [$VERSION]" CHANGELOG.md; then
  echo "CHANGELOG.md must contain a section heading: ## [$VERSION]" >&2
  exit 1
fi

if [[ -n "$(git status --porcelain)" ]]; then
  echo "Working tree is not clean. Commit or stash before releasing." >&2
  exit 1
fi

TAG="v$VERSION"
if git rev-parse "$TAG" >/dev/null 2>&1; then
  echo "Tag $TAG already exists." >&2
  exit 1
fi

git tag -a "$TAG" -m "Release $TAG"
echo "Created annotated tag $TAG"

if [[ "$PUSH" -eq 1 ]]; then
  branch="$(git rev-parse --abbrev-ref HEAD)"
  git push origin "$branch"
  git push origin "$TAG"
  echo "Pushed $branch and $TAG. GitHub Actions will build the AppImage and publish the Release."
else
  echo "To publish: git push origin $(git rev-parse --abbrev-ref HEAD) && git push origin $TAG"
fi
