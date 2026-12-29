set -x
mkdir -p out
P=com.hands.agent
adb root; sleep 3
adb install -g app/app/build/outputs/apk/debug/app-debug.apk
adb logcat -c
shot() { sleep ${2:-4}; adb exec-out screencap -p > out/$1.png; }
adb shell monkey -p $P -c android.intent.category.LAUNCHER 1; shot a1main 8
adb shell am start -n $P/.SettingsActivity; shot a2settings
adb shell input swipe 500 1900 500 500 300; shot a3settings
adb shell input swipe 500 1900 500 300 200; adb shell input swipe 500 1900 500 300 200; shot a4settings
adb shell settings put secure enabled_accessibility_services $P/$P.AgentService
adb shell settings put secure accessibility_enabled 1
adb shell input keyevent HOME; shot a5pointer 8
adb shell am start -n $P/.MainActivity; shot a6main 6
adb shell am start -n $P/.SettingsActivity; sleep 4
adb shell input tap 867 1155; shot a7tapped 6
adb shell settings get secure enabled_accessibility_services > out/state.txt
adb shell cmd package query-activities -a android.intent.action.MAIN -c android.intent.category.LAUNCHER $P | grep -E "name=" >> out/state.txt
adb shell pidof $P >> out/state.txt
adb shell input keyevent HOME; shot a8home 8
adb logcat -d | grep -E -A25 "FATAL EXCEPTION" > out/crash.txt
true
