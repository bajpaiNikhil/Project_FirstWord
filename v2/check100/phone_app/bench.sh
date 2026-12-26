#!/bin/bash
# Measures the v2 model on the connected phone, the same way as android/bench.sh.   ./bench.sh [trial]
# Full run: about 30 minutes, results in work/v2/bench/raw. Trial: about two minutes, results in a temporary folder.
# Keep the phone plugged in, unlocked and untouched.
set -euo pipefail
cd "$(dirname "$0")"
export JAVA_HOME="${JAVA_HOME:-/Applications/Android Studio.app/Contents/jbr/Contents/Home}"
adb="$HOME/Library/Android/sdk/platform-tools/adb"
app=com.firstword.v2check.bench; there=/sdcard/Android/data/$app/files
if [ "${1:-}" = trial ]; then out=$(mktemp -d)/raw; extra="--ei limit 20 --ei seconds 20"; loads=2; else out="${OUT:-../../../work/v2/bench}/raw"; extra=""; loads=10; fi
mkdir -p "$out"

./gradlew -q :app:installBenchmark
battery() { "$adb" shell dumpsys battery | tr -d '\r' | awk -v k="$1:" '$1==k{print $2}'; }
level=$(battery level); temp=$(battery temperature)
[ "$level" -gt 50 ] || { echo "Battery is $level%. Charge it above 50% first."; exit 1; }
[ "$temp" -lt 350 ] || { echo "Phone is at $((temp / 10)) °C. Let it cool below 35 °C first."; exit 1; }

run() {   # mode, longest wait in seconds, seconds between checks (checking wakes the phone, so rarely)
  "$adb" shell am force-stop $app; "$adb" shell rm -f "$there/$1.done" "$there/$1.error"
  "$adb" shell am start -n $app/com.firstword.v2check.bench.BenchActivity --es mode "$1" $extra >/dev/null
  for _ in $(seq $(($2 / $3))); do
    sleep "$3"; found=$("$adb" shell ls "$there" 2>/dev/null | tr -d '\r' || true)
    if grep -qx "$1.done" <<<"$found"; then return; fi
    if grep -qx "$1.error" <<<"$found"; then "$adb" shell cat "$there/$1.error"; exit 1; fi
  done
  echo "$1 did not finish in $2 s"; exit 1
}
pull() { "$adb" exec-out cat "$there/$1.csv" > "$out/$1.csv"; }

echo "while typing"; run paced 300 10; pull paced
# Lowest p95 while typing wins, and every later measurement uses it.
threads=$(tail -n +2 "$out/paced.csv" | sort -t, -k1,1n -k2,2g | awk -F, '{v[$1,++n[$1]]=$2} END{for(t in n){i=int(n[t]*0.95+0.5); if(!b||v[t,i]<b){b=v[t,i];w=t}} print w}')
extra="$extra --ei threads $threads"; echo "best thread count: $threads"
echo "in a chat"; run chat 180 10; pull chat
echo "back to back"; run speed 180 10; pull speed
"$adb" uninstall $app >/dev/null; ./gradlew -q :app:installBenchmark   # so the first launch really unpacks the model
echo "load"; run load 60 2
"$adb" shell cat "$there/load.csv" | tr -d '\r' > "$out/first_launch_ms.txt"; "$adb" shell rm -f "$there/load.csv"
for _ in $(seq $loads); do run load 60 2; done
{ echo "start,ms"; "$adb" shell cat "$there/load.csv" | tr -d '\r' | awk '{print NR-1","$0}'; } > "$out/load.csv"
for mode in memory precision; do echo "$mode"; run $mode 180 5; pull $mode; done
for mode in control heat; do echo "$mode"; run $mode 700 20; pull $mode; done   # idle first, then the model

prop() { "$adb" shell getprop "$1" | tr -d '\r'; }
cat > "$out/../device.json" <<J
{"measured": "$(date +%F)", "model": "$(prop ro.product.model)", "chip": "$(prop ro.soc.model)", "android": "$(prop ro.build.version.release)",
 "build": "$(prop ro.build.display.id)", "app_build": "benchmark (release, not debuggable)",
 "onnxruntime": "$(sed -n 's/^onnxruntime = "\(.*\)"/\1/p' gradle/libs.versions.toml)", "model_id": "$(shasum -a 256 app/src/main/assets/v2.onnx | cut -c1-12)",
 "threads": $threads, "battery_percent_at_start": $level, "battery_c_at_start": $(awk "BEGIN{print $temp/10}")}
J
"$adb" shell am force-stop $app
echo "Saved to $out"
