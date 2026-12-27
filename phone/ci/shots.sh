#!/bin/bash
# Runs on a CI emulator: opens every screen, takes pictures, fails on a crash.
set -ex
PKG=com.hands.agent
mkdir -p shots
snap() { sleep "${2:-3}"; adb exec-out screencap -p > "shots/$1.png"; }
seed() { adb push "phone/ci/$1.xml" "/data/local/tmp/$1.xml"; adb shell "run-as $PKG mkdir -p shared_prefs && run-as $PKG cp /data/local/tmp/$1.xml shared_prefs/$1.xml"; }

adb install -r out/SkyHand-Phone.apk
adb shell pm grant $PKG android.permission.RECORD_AUDIO
adb logcat -c
adb shell settings put global hide_error_dialogs 1
sleep 20
seed p
adb shell am start -W -n $PKG/.MainActivity; snap 1-home 6
adb shell am start -W -n $PKG/.ChatActivity; snap 2-chat-new
adb shell am force-stop $PKG
seed chat
adb shell am start -W -n $PKG/.ChatActivity; snap 3-chat
read -r W H < <(adb shell wm size | grep -o '[0-9]*x[0-9]*' | tail -1 | tr x ' ')
adb shell input tap $((W / 2)) $((H * 94 / 100)); snap 4-keyboard
adb shell input keyevent KEYCODE_BACK
adb shell settings put secure enabled_accessibility_services $PKG/$PKG.AgentService
adb shell settings put secure accessibility_enabled 1
adb shell input keyevent KEYCODE_HOME; snap 5-pointer 6
adb shell am start -W -n $PKG/.MainActivity; snap 6-home-ready
adb shell input swipe $((W / 2)) $((H * 8 / 10)) $((W / 2)) $((H * 2 / 10)) 300; snap 7-home-lower 2
adb shell input keyevent KEYCODE_HOME; sleep 2
adb shell input swipe $((W / 2)) $((H * 85 / 100)) $((W / 2)) $((H * 2 / 10)) 250; snap 8-icon
adb logcat -d -s AndroidRuntime:E > shots/crash.txt
! grep -q "$PKG" shots/crash.txt
