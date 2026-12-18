#!/usr/bin/env bash
# Print the body of the "## [<version>] - <date>" section of a changelog,
# without the heading and without leading or trailing blank lines.
#
# Usage: changelog-section.sh <version> [file]   (file defaults to CHANGELOG.md)

set -eu

VERSION="${1:?Usage: changelog-section.sh <version> [file]}"
FILE="${2:-CHANGELOG.md}"

[[ -f "${FILE}" ]] || { echo "changelog-section: file not found: ${FILE}" >&2; exit 1; }

# The version is compared literally (it is read from the environment, not
# interpolated into a pattern), so the dots in it are not wildcards.
BODY="$(VERSION="${VERSION}" awk '
  BEGIN { prefix = "## [" ENVIRON["VERSION"] "]" }
  index($0, "## [") == 1 {
    if (in_section) { exit }
    if (index($0, prefix) == 1) { in_section = 1 }
    next
  }
  in_section { lines[++n] = $0 }
  END {
    first = 1
    while (first <= n && lines[first] ~ /^[[:space:]]*$/) { first++ }
    last = n
    while (last >= first && lines[last] ~ /^[[:space:]]*$/) { last-- }
    for (i = first; i <= last; i++) { print lines[i] }
  }
' "${FILE}")"

if [[ -z "${BODY}" ]]; then
  echo "changelog-section: no entries for version ${VERSION} in ${FILE}" >&2
  exit 1
fi

printf '%s\n' "${BODY}"
