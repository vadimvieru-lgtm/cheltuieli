[app]
title = Cheltuieli
package.name = cheltuieli
package.domain = ro.exemplu
source.dir = .
source.include_exts = py,png,kv
version = 1.0
requirements = python3,kivy==2.3.0,sqlite3,pyjnius
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/icon.png
android.archs = arm64-v8a, armeabi-v7a
android.api = 34
android.minapi = 24
android.build_tools_version = 34.0.0
android.accept_sdk_license = True
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
