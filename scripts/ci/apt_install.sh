#!/usr/bin/env bash
# Install apt packages on a GitHub-hosted runner, retrying when the mirror is unreachable.
#
# The runner's default mirror list resolves through azure.archive.ubuntu.com, whose DNS
# lookups have failed for hours at a time ("Temporary failure resolving"). Each attempt
# lets apt retry single downloads; after a failed attempt the sources are pointed at
# archive.ubuntu.com directly and the whole update + install runs again.
#
# Usage: bash scripts/ci/apt_install.sh package [package ...]
# APT_SOURCE_FILES and APT_RETRY_DELAY exist only so the retry path can be exercised locally.
set -u

if [ "$#" -eq 0 ]; then
  echo "usage: $0 package [package ...]" >&2
  exit 2
fi

attempts=3
delay="${APT_RETRY_DELAY:-20}"
read -r -a source_files <<< "${APT_SOURCE_FILES:-/etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list}"

for attempt in $(seq 1 "$attempts"); do
  if sudo apt-get -o Acquire::Retries=3 update \
    && sudo apt-get -o Acquire::Retries=3 install -y "$@"; then
    exit 0
  fi
  if [ "$attempt" -eq "$attempts" ]; then
    break
  fi
  echo "::warning::apt attempt $attempt of $attempts failed; switching sources to archive.ubuntu.com"
  for file in "${source_files[@]}"; do
    if [ -f "$file" ]; then
      sudo sed -i -E \
        -e 's#mirror\+file:/etc/apt/apt-mirrors\.txt#http://archive.ubuntu.com/ubuntu/#g' \
        -e 's#https?://azure\.archive\.ubuntu\.com/ubuntu/?#http://archive.ubuntu.com/ubuntu/#g' \
        "$file"
    fi
  done
  sleep $((attempt * delay))
done

echo "::error::apt install failed after $attempts attempts: $*" >&2
exit 1
