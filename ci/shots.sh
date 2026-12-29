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
adb shell am force-stop $P
adb shell "mkdir -p /data/data/$P/shared_prefs; echo '<?xml version=\"1.0\" encoding=\"utf-8\"?><map><int name=\"theme\" value=\"1\" /><int name=\"cursorStyle\" value=\"4\" /><int name=\"font\" value=\"2\" /><int name=\"pointerSize\" value=\"2\" /></map>' > /data/data/$P/shared_prefs/p.xml; chmod 666 /data/data/$P/shared_prefs/p.xml; chown \$(stat -c %u:%g /data/data/$P) /data/data/$P/shared_prefs /data/data/$P/shared_prefs/p.xml; restorecon -R /data/data/$P"
adb shell am start -n $P/.MainActivity; shot a6purple 8
adb shell am start -n $P/.ChatActivity; shot a7chat
adb shell am start -n $P/.SettingsActivity; shot a8settings
adb shell pm enable $P/.Icon2; adb shell pm disable $P/.Icon0
adb shell monkey -p $P -c android.intent.category.LAUNCHER 1; shot a9icon2
adb logcat -d | grep -E -A25 "FATAL EXCEPTION" > out/crash.txt
true
