#!/bin/bash
# Builds Notepad.apk from ../index.html. Needs, on Debian or Ubuntu:
#   apt install default-jdk aapt apksigner zipalign dalvik-exchange android-sdk-platform-23 nodejs npm python3-pil
# Usage: KEYSTORE=/path/to/notepad-signing.keystore KEYSTORE_PASS=... ./build.sh [output.apk]
# Android only installs an update signed with the same key, so keep the
# keystore safe and out of this repository.
set -euo pipefail
cd "$(dirname "$0")"
OUT=$(realpath -m "${1:-build/Notepad.apk}")
: "${KEYSTORE:?set KEYSTORE to the signing keystore}" "${KEYSTORE_PASS:?set KEYSTORE_PASS}"
SDK=/usr/lib/android-sdk/platforms/android-23/android.jar
VERSION=$(sed -n 's/.*const APP_VERSION = "\([0-9.]*\)".*/\1/p' ../index.html)
CODE=$(python3 -c "print(round(float('$VERSION')*1000))")
rm -rf build/work; mkdir -p build/work/{assets/lib,classes,res,npm}
W=$PWD/build/work

# The libraries the page normally downloads, packed in so everything works offline.
cd "$W/npm"
echo '{"private":true}' > package.json
npm install --silent --no-audit --no-fund --ignore-scripts html-docx-js@0.3.1 mammoth@1.6.0 pptxgenjs@3.12.0 \
  @kenjiuno/msgreader@1.28.0 @kenjiuno/decompressrtf@0.1.4 @anthropic-ai/sdk@0.115.0 buffer@6.0.3 esbuild@0.25.0
node node_modules/esbuild/install.js
cp node_modules/html-docx-js/dist/html-docx.js node_modules/mammoth/mammoth.browser.min.js node_modules/pptxgenjs/dist/pptxgen.bundle.js "$W/assets/lib/"
echo 'import { Buffer } from "buffer"; globalThis.Buffer ??= Buffer; globalThis.global ??= globalThis;' > shim.js
bundle() { npx esbuild "$1" --bundle --minify --format=esm --platform=browser --inject:./shim.js --alias:buffer=./node_modules/buffer/index.js --external:node:* --log-level=error --outfile="$W/assets/lib/$2"; }
echo 'export * from "@kenjiuno/msgreader"; export { default } from "@kenjiuno/msgreader";' > msg.js; bundle msg.js msgreader.js
echo 'export * from "@kenjiuno/decompressrtf";' > rtf.js; bundle rtf.js decompressrtf.js
echo 'export * from "@anthropic-ai/sdk"; export { default } from "@anthropic-ai/sdk";' > ai.js; bundle ai.js anthropic.js
cd "$OLDPWD"

cp android.js "$W/assets/"
python3 - "$W" <<'PY'
import re, sys
from PIL import Image, ImageDraw
w = sys.argv[1]
page = open('../index.html', encoding='utf-8', newline='').read()
for url, name in {
    'https://unpkg.com/html-docx-js@0.3.1/dist/html-docx.js': 'html-docx.js',
    'https://unpkg.com/mammoth@1.6.0/mammoth.browser.min.js': 'mammoth.browser.min.js',
    'https://unpkg.com/pptxgenjs@3.12.0/dist/pptxgen.bundle.js': 'pptxgen.bundle.js',
    'https://esm.sh/@kenjiuno/msgreader@1.28.0': 'msgreader.js',
    'https://esm.sh/@kenjiuno/decompressrtf@0.1.4': 'decompressrtf.js',
    'https://esm.sh/@anthropic-ai/sdk@0.115.0': 'anthropic.js',
}.items():
    assert page.count(url) == 1, url
    page = page.replace(url, './lib/' + name)
page = page.replace('<head>', '<head>\n<script src="android.js"></script>', 1)
open(w + '/assets/index.html', 'w', encoding='utf-8', newline='').write(page)

def icon(size, front):
    S = 1024
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    k = .62 if front else .92           # adaptive icons are cropped to a shape
    at = lambda x, y: (S/2 + (x-.5)*S*k, S/2 + (y-.5)*S*k)
    if not front: d.rounded_rectangle([at(0, 0), at(1, 1)], S*.2, fill='#181825')
    d.rounded_rectangle([at(.2, .12), at(.8, .88)], S*.06*k, fill='#cdd6f4')
    d.rounded_rectangle([at(.2, .12), at(.8, .27)], S*.06*k, fill='#89b4fa')
    d.rectangle([at(.2, .2), at(.8, .27)], fill='#89b4fa')
    for y, x in ((.4, .7), (.53, .7), (.66, .55)): d.rounded_rectangle([at(.3, y), at(x, y+.045)], S*.02, fill='#45475a')
    return im.resize((size, size), Image.LANCZOS)
import os
for name, dpi in (('mdpi', 1), ('hdpi', 1.5), ('xhdpi', 2), ('xxhdpi', 3), ('xxxhdpi', 4)):
    d = f'{w}/res/mipmap-{name}'; os.makedirs(d)
    icon(int(48*dpi), False).save(d + '/icon.png'); icon(int(108*dpi), True).save(d + '/icon_front.png')
PY
cp -r res/. "$W/res/"

javac -nowarn -Xlint:-options -source 8 -target 8 -bootclasspath "$SDK" -d "$W/classes" src/com/jasonfreih/notepad/*.java
dalvik-exchange --dex --min-sdk-version=24 --output="$W/classes.dex" "$W/classes"
# Android 11 and later refuse an app whose resource table is compressed (-0 arsc).
aapt package -f -0 arsc -M AndroidManifest.xml -S "$W/res" -A "$W/assets" -I "$SDK" --min-sdk-version 24 --target-sdk-version 34 \
  --version-code "$CODE" --version-name "$VERSION" -F "$W/raw.apk"
(cd "$W" && aapt add raw.apk classes.dex >/dev/null)
zipalign -f 4 "$W/raw.apk" "$W/aligned.apk"
mkdir -p "$(dirname "$OUT")"
apksigner sign --ks "$KEYSTORE" --ks-pass env:KEYSTORE_PASS --min-sdk-version 24 --out "$OUT" "$W/aligned.apk"
rm -f "$OUT.idsig"
apksigner verify --min-sdk-version 24 --print-certs "$OUT" | head -2
echo "Built $OUT, version $VERSION"
