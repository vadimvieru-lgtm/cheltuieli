[app]
title = Cheltuieli
package.name = cheltuieli
package.domain = ro.exemplu
source.dir = .
source.include_exts = py,png,kv
version = 1.0
requirements = python3==3.11.5,hostpython3==3.11.5,kivy==2.3.0,sqlite3,pyjnius
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/icon.png
android.archs = arm64-v8a, armeabi-v7a
android.api = 34
android.minapi = 24
android.sdk = 34
android.ndk = 25b
android.ndk_path = /home/runner/.buildozer/android/platform/android-sdk/ndk/25.2.9519653
android.skip_update = True
android.accept_sdk_license = True
android.allow_backup = True

[buildozer]
log_level = 1
warn_on_root = 1
