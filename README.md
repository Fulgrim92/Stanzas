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

## The library

The full library lives in `library/` and the app downloads it on first start,
then only what changed. It is built by GitHub Actions from public-domain sources,
always verbatim; units are whole poems, cantos, letters, chapters or aphorisms.

- **PoetryDB** (Project Gutenberg texts of English poets)
- **Project Gutenberg**, via the GITenberg mirror and the GUTINDEX catalogue
- **Perseus Digital Library** (Greek and Latin, CC BY-SA 4.0)
- **Wikisource** in German, Italian, French and English, cached in `sources/wikisource/`
  by the *Fetch Wikisource* workflow (monthly, or run it by hand)

Translations: published public-domain translations are matched to the original by
canto, chapter or aphorism number and only kept when the lengths are consistent.
Everything else has a *Translate ↗* button that opens DeepL or Google Translate.

`library/build-log.txt` says what was found; `library/dropped.txt` lists every unit
that was left out, with the reason. To add a source, edit `tools/build_library.py`
or `tools/wikisource.py` and push: the library rebuilds itself.
