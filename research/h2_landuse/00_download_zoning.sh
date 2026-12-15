#!/bin/sh
# Download the two zoning files (data.gov.tw 156197). Usage: sh 00_download_zoning.sh <folder>
# The publisher replaces files in place: if a hash differs, the edition has changed.
set -e
base=https://data.taipei/api/dataset/3bab0a01-7936-4218-8cb5-f74dfcb43dda/resource
cd "$1"
curl -fsSL -o main.zip "$base/10196e7d-2460-4b8a-b1d2-84001d09d7a4/download"
curl -fsSL -o detail.zip "$base/0cb6e68a-87c1-4846-b766-bcde3ebe179c/download"
sha256sum -c <<'SUMS'
7abe625f329454e1079bc449d3c71f54c7e58eeafecdb71eb2e64f88f3c7f146  main.zip
d89e3ab3dcdc60de2b2b83987c0774d87ae3037d53af2adf5a28f47b3a44a21b  detail.zip
SUMS
