#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "usage: $0 <release-tag> <asset-path>" >&2
  exit 2
fi

release_tag=$1
asset_path=$2

if [[ ! -f "$asset_path" ]]; then
  echo "release asset does not exist: $asset_path" >&2
  exit 1
fi

if ! release_state=$(gh release view "$release_tag" --json isDraft --jq .isDraft 2>&1); then
  case "$release_state" in
    *"release not found"*|*"HTTP 404: Not Found"*)
      echo "No GitHub Release exists for tag $release_tag; skipping attachment until it is published."
      exit 0
      ;;
    *)
      echo "$release_state" >&2
      echo "Failed to inspect GitHub Release $release_tag." >&2
      exit 1
      ;;
  esac
fi
is_draft=$release_state
case "$is_draft" in
  true)
    echo "Release $release_tag is still a draft; no asset uploaded."
    exit 0
    ;;
  false)
    ;;
  *)
    echo "Could not determine whether release $release_tag is published." >&2
    exit 1
    ;;
esac

gh release upload "$release_tag" "$asset_path" --clobber
