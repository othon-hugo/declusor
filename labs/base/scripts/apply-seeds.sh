#!/bin/bash
set -euo pipefail

# Generic categorized seed runner for Declusor Labs.
# Iterates over sorted category directories under the given seeds root:
#   1. Copies files from <category>/rootfs/ into / without clobbering existing
#      system directory permissions or symlinks (e.g. /var/run -> /run).
#   2. Executes <category>/setup.sh (if present) with SEED_DIR set.

SEEDS_ROOT="${1:-/tmp/seeds}"

apply_rootfs() {
    local rootfs_dir="$1"
    local src rel dest

    while IFS= read -r -d '' src; do
        rel="${src#"$rootfs_dir"/}"
        dest="/$rel"
        mkdir -p "$(dirname "$dest")"
        cp -p "$src" "$dest"
    done < <(find "$rootfs_dir" -type f ! -path '*/__pycache__/*' ! -name '*.pyc' -print0)
}

if [ ! -d "$SEEDS_ROOT" ]; then
    echo "[-] Seeds directory not found: $SEEDS_ROOT" >&2
    exit 1
fi

for cat_dir in "$SEEDS_ROOT"/*; do
    [ -d "$cat_dir" ] || continue
    cat_name="$(basename "$cat_dir")"
    echo "[*] Applying seed category: $cat_name"

    if [ -d "$cat_dir/rootfs" ]; then
        apply_rootfs "$cat_dir/rootfs"
    fi

    if [ -f "$cat_dir/setup.sh" ]; then
        SEED_DIR="$cat_dir" bash "$cat_dir/setup.sh"
    fi
done
