set -x
mkdir -p out
P=com.hands.agent
adb root; sleep 3
adb install -g app/app/build/outputs/apk/debug/app-debug.apk
adb logcat -c
shot() { sleep ${2:-4}; adb exec-out screencap -p > out/$1.png; }
send() { adb shell am broadcast -a smoke -p $P "$@"; }
adb shell monkey -p $P -c android.intent.category.LAUNCHER 1; shot a1main 8
adb shell am start -n $P/.SettingsActivity; shot a2settings
adb shell input swipe 500 1900 500 500 300; shot a3settings
adb shell settings put secure enabled_accessibility_services $P/$P.AgentService
adb shell settings put secure accessibility_enabled 1
adb shell input keyevent HOME; shot a4pointer 8
for s in 3 7 10 11 12 13 14 15; do send --ei style $s --ei round 30; shot p$s 3; done
send --ei style 15 --ei round 0; shot p15r0 3
send --ei style 15 --ei round 100; shot p15r100 3
adb shell am start -a android.settings.SETTINGS; shot b1settings 6
send --es find "'About emulated device'"; shot b2found 20
send --es find "'zzz nothing here'"; shot b3missing 20
adb logcat -d -s SMOKE > out/find.txt
adb shell pidof $P > out/state.txt
adb logcat -d | grep -E -A25 "FATAL EXCEPTION" > out/crash.txt
true
