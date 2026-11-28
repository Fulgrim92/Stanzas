"""Patch the generated Capacitor Android project: fixed signing key and version."""
import re, sys
build = int(sys.argv[1])
p = 'android/app/build.gradle'
s = open(p, encoding='utf-8').read()
s = re.sub(r'versionCode\s+\d+', f'versionCode {build}', s, count=1)
s = re.sub(r'versionName\s+"[^"]*"', f'versionName "1.{build}"', s, count=1)
sign = '''
    signingConfigs {
        debug {
            storeFile file("${rootDir}/../signing/debug.keystore")
            storePassword "android"
            keyAlias "androiddebugkey"
            keyPassword "android"
        }
    }
'''
if 'signingConfigs' not in s:
    s = s.replace('android {', 'android {' + sign, 1)
open(p, 'w', encoding='utf-8').write(s)
print(re.findall(r'version(?:Code|Name)\s+\S+', s), 'signing' in s)
