#!/bin/bash
# Takes the compiled icon and Freaky's helper from the latest published app, when their sources
# have not changed since its tag. Any other exit code than 0 means: compile them again.
#   packaging/reuse_icon.sh icon     (needs gh, GH_TOKEN and GITHUB_REPOSITORY)
set -euo pipefail
out=${1:?usage: reuse_icon.sh OUTPUT_FOLDER}
sources=(packaging/CrateFreak.icon packaging/freaky packaging/compile_icon.sh)

releases="repos/$GITHUB_REPOSITORY/releases"
zip=CrateFreak-mac-arm64.zip
read -r tag asset < <(gh api "$releases/latest" \
  --jq "[.tag_name, (.assets[] | select(.name == \"$zip\") | .id)] | @tsv")
test -n "$asset"
git fetch --quiet --depth=1 origin "+refs/tags/$tag:refs/tags/$tag"
if ! git diff --quiet "refs/tags/$tag" HEAD -- "${sources[@]}"; then
  echo "The sources changed since $tag: compile again."
  exit 1
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
gh api -H "Accept: application/octet-stream" "$releases/assets/$asset" > "$tmp/$zip"
app=CrateFreak.app/Contents
mkdir -p "$out"
unzip -q -o -j "$tmp/$zip" \
  "$app/Resources/Assets.car" "$app/Resources/CrateFreak.icns" "$app/Frameworks/freaky" -d "$out"
test -s "$out/Assets.car" && test -s "$out/CrateFreak.icns" && test -s "$out/freaky"
echo "Same sources as $tag: reused."
