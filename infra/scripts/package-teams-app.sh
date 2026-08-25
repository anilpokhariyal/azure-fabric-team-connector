#!/usr/bin/env bash
# Build teams/manifest/sales-data-agent.zip for sideloading.
set -euo pipefail

BOT_APP_ID="${BOT_APP_ID:?Set BOT_APP_ID}"
FUNC_HOST="${FUNC_HOST:?Set FUNC_HOST}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
MANIFEST_DIR="${ROOT}/teams/manifest"
BUILD_DIR="${MANIFEST_DIR}/build"
ZIP_PATH="${MANIFEST_DIR}/sales-data-agent.zip"

python3 "${SCRIPT_DIR}/generate-teams-icons.py"

rm -rf "${BUILD_DIR}"
mkdir -p "${BUILD_DIR}"

sed \
  -e "s/00000000-0000-0000-0000-000000000000/${BOT_APP_ID}/g" \
  -e "s/YOUR_FUNCTION_APP.azurewebsites.net/${FUNC_HOST}/g" \
  "${MANIFEST_DIR}/manifest.json" > "${BUILD_DIR}/manifest.json"

cp "${MANIFEST_DIR}/color.png" "${MANIFEST_DIR}/outline.png" "${BUILD_DIR}/"

rm -f "${ZIP_PATH}"
(
  cd "${BUILD_DIR}"
  zip -q "${ZIP_PATH}" manifest.json color.png outline.png
)

echo "==> Teams app package: ${ZIP_PATH}"
echo "    Upload in Teams → Apps → Manage your apps → Upload an app (custom app)"
