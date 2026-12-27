#!/bin/bash
set -euo pipefail
cd -- "$(dirname "$(realpath "$0")")"
[[ $EUID != 0 ]] || { echo 'Run as a normal user'; exit 1; }
export JAVA_HOME="$PWD/.tools/jre"
export PATH="$JAVA_HOME/bin:$PATH"
sdk="$PWD/.tools/android-15"
api="$PWD/.tools/android-35/android.jar"
[[ -x $sdk/aapt2 && -x $JAVA_HOME/bin/java ]] || { echo "Run bash setup.sh first"; exit 1; }
sha256sum --check components.sha256
out=$(mktemp -d "$PWD/.tools/run-XXXXXXXX")
trap 'rm -rf -- "$out"' EXIT
mkdir -p "$out"/{gen,classes,dex,lib}
cp -R native/* "$out/lib/"
"$sdk/aapt2" compile --dir res -o "$out/res.zip"
"$sdk/aapt2" link -o "$out/base.apk" --manifest AndroidManifest.xml -A assets -I "$api" --java "$out/gen" "$out/res.zip"
mapfile -d '' sourceFiles < <(find java "$out/gen" -name '*.java' -print0)
java -jar .tools/ecj.jar -1.8 -proc:none -warn:none -cp "$api:libs/xz.jar" -d "$out/classes" "${sourceFiles[@]}"
mapfile -d '' bytecode < <(find "$out/classes" -name '*.class' -print0)
"$sdk/d8" --min-api 28 --lib "$api" --output "$out/dex" "${bytecode[@]}" libs/xz.jar
(cd "$out"; cp dex/classes.dex .; zip -q -0 base.apk classes.dex lib/*/*.so)
"$sdk/zipalign" -P 16 -f 4 "$out/base.apk" "$out/aligned.apk"
"$sdk/zipalign" -c -P 16 4 "$out/aligned.apk"
"$sdk/aapt2" dump badging "$out/aligned.apk" | grep -E "^package:|^native-code:|^targetSdkVersion:"
if [[ ${1:-} == check ]]; then echo 'Pre-sign checks passed'; exit; fi
umask 077
mkdir -p signing dist
if [[ ! -e signing/luma.p12 ]]; then
 if [[ ! -e signing/password ]]; then
   head -c 36 /dev/urandom | base64 >signing/password
 fi
 keytool -genkeypair -storetype PKCS12 -keystore signing/luma.p12 -storepass:file signing/password -alias luma -keyalg RSA -keysize 3072 -validity 10000 -dname "CN=Luma Local Build"
fi
apk=dist/Luma-arm64.apk
"$sdk/apksigner" sign --ks signing/luma.p12 --ks-pass file:signing/password --ks-key-alias luma --out "$apk" "$out/aligned.apk"
"$sdk/apksigner" verify --verbose --print-certs "$apk"
sha256sum "$apk" >"$apk.sha256"
ls -lh "$apk"
