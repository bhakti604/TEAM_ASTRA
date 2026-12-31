# PRATISAAD for Android

A small Capacitor 8 app that opens the running PRATISAAD website. It holds no complaint data and no keys. Without a connection it shows its own page with a retry button and the helpline numbers. It asks for the location only when somebody presses "Use my current location", never in the background. Taking a photo opens the phone's own camera app.

You need Android SDK 36 and Java 21. Android Studio brings both.

## Try it on this computer

1. Start the site with `scripts\dev.ps1`, then an emulator or a phone with USB debugging.
2. Build and install:

```powershell
cd mobile
npm install
npm run sync
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
cd android
.\gradlew.bat assembleDebug
$adb = "$env:ANDROID_HOME\platform-tools\adb.exe"
& $adb reverse tcp:3000 tcp:3000     # the phone reaches this computer's site
& $adb reverse tcp:8000 tcp:8000
& $adb install -r "$env:LOCALAPPDATA\pratisaad-android\app\outputs\apk\debug\app-debug.apk"
```

The output goes to `%LOCALAPPDATA%\pratisaad-android`, because OneDrive locks files while Gradle works.

## Another address

```powershell
$env:PRATISAAD_URL = "https://your-site"
npm run sync
```

Then build again. Use https for anything outside a test. A release for other people also needs a signing key, which must never be put in this folder.

`make_icons.py` redraws the app icon and splash picture from `frontend/public/icons`.
