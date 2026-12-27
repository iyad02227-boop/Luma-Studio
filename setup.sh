#!/bin/bash
set -euo pipefail
cd -- "$(dirname "$(realpath "$0")")"
[[ $(uname -m) == x86_64 && $EUID != 0 ]] || { echo "Use your normal Linux x86_64 account"; exit 1; }
for tool in curl unzip zip tar sha256sum; do command -v "$tool" >/dev/null || { echo "Missing $tool"; exit 1; }; done
echo 'Android SDK terms: https://developer.android.com/studio/terms'
read -rp 'Type yes if you accept the Android SDK license to download the tools: ' answer
[[ $answer == yes ]] || exit 1
mkdir -p .tools
cd .tools
fetch(){
 local file=$1 url=$2 sum=$3
 if ! echo "$sum  $file" | sha256sum --check --status; then
   curl -fL --retry 3 --proto '=https' "$url" -o "$file.part"
   echo "$sum  $file.part" | sha256sum -c -
   mv "$file.part" "$file"
 fi
}
fetch jre.tar.gz 'https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jre_x64_linux_hotspot_21.0.13.1_2.tar.gz' 18f44fab9065217f3ba61d0eef8a7b5f3c3713aa7293001b0d4ac10ede3850f0
fetch ecj.jar https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.38.0/ecj-3.38.0.jar 97c566b120009c203a2fc8b291f4a9adbc171cf1ccb70f06f6b4e1828c00ce8e
fetch platform.zip https://dl.google.com/android/repository/platform-35_r02.zip 0988cacad01b38a18a47bac14a0695f246bc76c1b06c0eeb8eb0dc825ab0c8e0
fetch build.zip https://dl.google.com/android/repository/build-tools_r35_linux.zip bd3a4966912eb8b30ed0d00b0cda6b6543b949d5ffe00bea54c04c81e1561d88
mkdir -p jre
tar -xzf jre.tar.gz --strip-components=1 -C jre
unzip -qo platform.zip android-35/android.jar
unzip -qo build.zip
chmod +x jre/bin/{java,keytool} android-15/{aapt2,d8,zipalign,apksigner}
echo 'Ready. Run bash build.sh'
