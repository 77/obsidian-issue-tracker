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

if ! is_draft=$(gh release view "$release_tag" --json isDraft --jq .isDraft); then
  echo "No GitHub Release exists for tag $release_tag; not creating one. Publish the release to trigger attachment." >&2
  exit 1
fi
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
