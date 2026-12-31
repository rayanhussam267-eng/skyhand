set -x
mkdir -p out
P=com.hands.agent
adb root; sleep 3
adb install -g app/app/build/outputs/apk/debug/app-debug.apk
adb logcat -c
shot() { sleep ${2:-4}; adb exec-out screencap -p > out/$1.png; }
send() { adb shell am broadcast -a smoke -p $P "$@"; }
C=content://com.android.contacts
adb shell content insert --uri $C/raw_contacts --bind account_type:n: --bind account_name:n:
adb shell content insert --uri $C/data --bind raw_contact_id:i:1 --bind mimetype:s:vnd.android.cursor.item/name --bind "data1:s:امي"
adb shell content insert --uri $C/data --bind raw_contact_id:i:1 --bind mimetype:s:vnd.android.cursor.item/phone_v2 --bind data1:s:0791234567
adb shell monkey -p $P -c android.intent.category.LAUNCHER 1; shot a1main 8
adb shell input swipe 500 1900 500 900 300; shot a1main2 2
adb shell am start -n $P/.SettingsActivity; shot a2settings
adb shell input swipe 500 1900 500 500 300; shot a3settings
adb shell settings put secure enabled_accessibility_services $P/$P.AgentService
adb shell settings put secure accessibility_enabled 1
adb shell input keyevent HOME; sleep 8
send --ez pack true
for i in $(seq 1 40); do sleep 10; send --ez packq true; sleep 1; adb logcat -d -s SMOKE | tail -1 | grep -q "ready=true" && break; done
adb shell cmd connectivity airplane-mode enable; adb shell svc wifi disable; adb shell svc data disable; sleep 8
say() { send --es say "'$2'"; shot $1 ${3:-4}; }
adb shell input keyevent HOME
send --ez mic true; shot c15mic 60
adb logcat -d -s SMOKE > out/find.txt
adb shell dumpsys alarm | grep -iE "deskclock" | head -20 > out/alarm.txt
adb shell pidof $P > out/state.txt
adb logcat -d | grep -E -A25 "FATAL EXCEPTION" > out/crash.txt
true
