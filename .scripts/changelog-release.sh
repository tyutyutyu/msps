#!/usr/bin/env bash
# Move the entries under "## [Unreleased]" of a changelog under a new
# "## [<version>] - <date>" heading and leave a fresh, empty "## [Unreleased]"
# above it. The date is today in UTC unless CHANGELOG_DATE is set.
#
# Usage: changelog-release.sh <version> [file]   (file defaults to CHANGELOG.md)
#
# Exits 1 and leaves the file unchanged when "## [Unreleased]" is missing or
# has no non-blank line, or when a section for <version> already exists.

set -eu

VERSION="${1:?Usage: changelog-release.sh <version> [file]}"
FILE="${2:-CHANGELOG.md}"
DATE="${CHANGELOG_DATE:-$(date -u +%Y-%m-%d)}"

[[ -f "${FILE}" ]] || { echo "changelog-release: file not found: ${FILE}" >&2; exit 1; }

# Write the result next to the original so the final mv is a same-filesystem
# rename and a failure never leaves a half-written file.
TMP="$(mktemp "${FILE}.XXXXXX")"
trap 'rm -f "${TMP}"' EXIT

# Exit codes of awk: 2 = no Unreleased section, 3 = Unreleased is empty,
# 4 = a section for the version already exists. All checks run before output.
status=0
VERSION="${VERSION}" DATE="${DATE}" awk '
  { lines[NR] = $0 }
  END {
    version_prefix = "## [" ENVIRON["VERSION"] "]"
    unreleased = 0
    for (i = 1; i <= NR; i++) {
      if (index(lines[i], version_prefix) == 1) { exists = 1 }
      if (!unreleased && index(lines[i], "## [Unreleased]") == 1) { unreleased = i }
    }
    if (!unreleased) { exit 2 }

    stop = NR + 1
    for (i = unreleased + 1; i <= NR; i++) {
      if (index(lines[i], "## [") == 1) { stop = i; break }
    }
    first = unreleased + 1
    while (first < stop && lines[first] ~ /^[[:space:]]*$/) { first++ }
    last = stop - 1
    while (last >= first && lines[last] ~ /^[[:space:]]*$/) { last-- }
    if (first > last) { exit 3 }
    if (exists) { exit 4 }

    for (i = 1; i <= unreleased; i++) { print lines[i] }
    print ""
    print "## [" ENVIRON["VERSION"] "] - " ENVIRON["DATE"]
    print ""
    for (i = first; i <= last; i++) { print lines[i] }
    if (stop <= NR) {
      print ""
      for (i = stop; i <= NR; i++) { print lines[i] }
    }
  }
' "${FILE}" > "${TMP}" || status=$?

case "${status}" in
  0) ;;
  2) echo "changelog-release: no '## [Unreleased]' section in ${FILE}" >&2; exit 1 ;;
  3) echo "changelog-release: '## [Unreleased]' in ${FILE} has no entries" >&2; exit 1 ;;
  4) echo "changelog-release: a section for ${VERSION} already exists in ${FILE}" >&2; exit 1 ;;
  *) echo "changelog-release: failed to process ${FILE}" >&2; exit 1 ;;
esac

chmod 0644 "${TMP}"
mv "${TMP}" "${FILE}"
