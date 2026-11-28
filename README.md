# Stanza

A private scrolling library of poems and quotes. The whole app is one file,
`www/index.html`; this project wraps it as an Android app with Capacitor 7.

## Get the APK without installing anything

1. Create a new private repository on GitHub and push this folder to its `main` branch.
2. Open the repository's **Actions** tab. The "Build APK" run starts on its own.
3. When it finishes, open the run and download the `stanza-apk` artifact.
   Unzip it and copy `app-debug.apk` to your phone.
4. Open the file on the phone and allow installation from that source.

## Build it on your own computer

Needs Node 20 or newer, JDK 21 and the Android SDK (Android Studio installs both).

    npm install
    npx cap add android
    npx cap sync android
    cd android && ./gradlew assembleDebug

The APK is at `android/app/build/outputs/apk/debug/app-debug.apk`.

## Use it without an APK

Open `www/index.html` in Chrome on the phone, or host the file anywhere, and
choose "Add to Home screen". Everything works except phone reminders, which
need the installed app.

## What is stored where

Saved passages, your settings and every text you paste in are kept in the
app's local storage on the phone. Nothing is sent anywhere. Uninstalling the
app or clearing its data removes them.

## Adding and changing passages

- In the app: Library, then "Add passage".
- Permanently: edit the `LIB` list near the bottom of `www/index.html`.
  A passage with `needsText: true` is an empty slot that asks for the text.
