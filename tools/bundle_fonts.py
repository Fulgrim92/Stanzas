"""Copy the Google Fonts the app uses into www/fonts so the APK measures and draws text offline."""
import re, os, urllib.request
CSS = 'https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500&family=Inter:wght@400;500;600&display=swap'
UA = {'User-Agent': 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36'}
os.makedirs('www/fonts', exist_ok=True)
css = urllib.request.urlopen(urllib.request.Request(CSS, headers=UA), timeout=60).read().decode()
for i, url in enumerate(sorted(set(re.findall(r'url\((https://[^)]+\.woff2)\)', css)))):
    name = f'f{i}.woff2'
    with open(f'www/fonts/{name}', 'wb') as fh:
        fh.write(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read())
    css = css.replace(url, name)
open('www/fonts/fonts.css', 'w').write(css)
p = 'www/index.html'
h = open(p, encoding='utf-8').read()
h = re.sub(r'<link href="https://fonts\.googleapis\.com/css2[^"]*" rel="stylesheet">', '<link href="fonts/fonts.css" rel="stylesheet">', h, count=1)
open(p, 'w', encoding='utf-8').write(h)
print('fonts bundled:', len(os.listdir('www/fonts')) - 1, 'files')
