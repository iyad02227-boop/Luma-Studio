#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
chmod -R a+rX ui/usr
chmod +x ui/usr/bin/luma-* ui/usr/local/bin/start-luma
tar --sort=name --mtime=@0 --exclude='__pycache__' --exclude='*.pyc' --owner=0 --group=0 --format=gnu -C ui -cf - usr/local/bin/start-luma usr/bin/luma-lock usr/bin/luma-terminal usr/bin/luma-notes usr/bin/luma-activity usr/share/luma usr/share/applications usr/share/themes usr/share/doc | xz -3 -T2 >assets/luma.tar.xz.new
mv assets/luma.tar.xz.new assets/luma.tar.xz
sed -i '/  assets\/luma.tar.xz$/d' components.sha256
sha256sum assets/luma.tar.xz >>components.sha256
