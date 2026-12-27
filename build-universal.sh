#!/bin/bash
set -euo pipefail
cd -- "$(dirname "$(realpath "$0")")"
A=$(ls -d /home/iyad/Unity/Hub/Editor/*/Editor/Data/PlaybackEngines/AndroidPlayer | tail -1)
bt=$A/SDK/build-tools/36.0.0; api=$A/SDK/platforms/android-36/android.jar
export JAVA_HOME=$A/OpenJDK PATH=$A/OpenJDK/bin:$PATH
o=$(mktemp -d); trap 'rm -rf "$o"' EXIT
mkdir -p $o/{gen,classes,lib} dist
cp -R native/* $o/lib/
$bt/aapt2 compile --dir res -o $o/res.zip
$bt/aapt2 link -o $o/base.apk --manifest AndroidManifest.xml -A assets -I $api --min-sdk-version 28 --target-sdk-version 28 --java $o/gen $o/res.zip
javac -nowarn -encoding UTF-8 --release 8 -cp $api:libs/xz.jar -d $o/classes $(find java $o/gen -name '*.java')
$bt/d8 --min-api 28 --lib $api --output $o $(find $o/classes -name '*.class') libs/xz.jar
(cd $o; zip -q -0 base.apk classes*.dex lib/*/*.so)
$bt/zipalign -P 16 -f 4 $o/base.apk $o/aligned.apk
K=$HOME/.luma-keys
$bt/apksigner sign --ks $K/old-debug.keystore --ks-key-alias androiddebugkey --ks-pass pass:android --next-signer --ks $K/release.p12 --ks-key-alias luma --ks-pass file:$K/pass --lineage $K/lineage --rotation-min-sdk-version 28 --out dist/Luma-Studio-3.0.0.apk $o/aligned.apk
