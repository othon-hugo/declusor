#!/bin/bash
set -euo pipefail

mkdir -p /run/nginx
chmod 644 /var/www/html/.env /var/www/html/robots.txt /var/www/html/index.html
chmod 644 /var/www/html/backups/db_migration_notes.txt /var/www/html/backups/nginx.conf.bak

# Initialize an exposed .git repository inside the web root with leaked commit history
git -C /var/www/html init -q -b main
git -C /var/www/html config user.name "Skiff Release Bot"
git -C /var/www/html config user.email "release-bot@skiff.declusor.local"

cat << 'EOF' > /var/www/html/config.php
<?php
// Temporary staging config — remove before prod cutover
$LEGACY_ADMIN_PASS = "SkiffLegacyAdmin_2025!";
$INTERNAL_API_TOKEN = "skiff_tok_a1b2c3d4e5f60718293a";
EOF

git -C /var/www/html add index.html config.php
git -C /var/www/html commit -q -m "chore: initial staging portal files"

rm -f /var/www/html/config.php
git -C /var/www/html add -A
git -C /var/www/html commit -q -m "fix: remove hardcoded staging config.php"
