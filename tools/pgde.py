"""Fetch classic German translations from Projekt Gutenberg-DE (projekt-gutenberg.org) into sources/pgde/<key>.json.

Every book listed here is in the public domain in the EU and the US (translator dead for more than 70 years,
published before 1931). Each chapter is stored with its heading and its text as lines; stanza and paragraph
breaks become empty lines. Translator's notes and footnotes are left out, so only the translation remains.

    python tools/pgde.py            fetch what is missing
    python tools/pgde.py --force    fetch everything again
"""
import html
import json
import os
import re
import sys
import time
import urllib.request

BASE = 'https://projekt-gutenberg.org/authors/'
BOOKS = {
    'laozi-wilhelm': ('laotse/books/tao-te-king', 'Richard Wilhelm (1911)'),
    'shakespeare-sonette-tieck': ('william-shakespeare/books/sonette-in-der-uebersetung-von-dorothea-tieck', 'Dorothea Tieck (1826)'),
    'dante-streckfuss': ('dante-alighieri/books/dante-alighieri-die-goettliche-komoedie', 'Karl Streckfuß (1824–26)'),
    'horaz-oden-voss': ('horaz/books/oden', 'Johann Heinrich Voß (1806)'),
    'vergil-idyllen-voss': ('vergil/books/idyllen', 'Johann Heinrich Voß (1797)'),
    'epiktet-hilty': ('epiktet/books/handbuechlein-der-moral', 'Carl Hilty (1904)'),
}
OUT = 'sources/pgde'
UA = 'StanzaLibraryBuilder/1.0 (private reading app; github.com/Fulgrim92/Stanzas)'


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception as e:  # noqa: BLE001
            print(f'  retry {i + 1} {url}: {e}', flush=True)
            time.sleep(5 * (i + 1))
    return None


def chapter(page):
    """(heading, lines) of one chapter page."""
    a = page.find('book-reader__chapter-header')
    b = page.find('gl-reading-mode', a)
    if a < 0:
        return None, []
    part = page[a:b if b > 0 else None]
    h = re.search(r'chapter-heading">(.*?)</h2>', part, re.S)
    heading = html.unescape(re.sub(r'<[^>]+>', '', h.group(1))).strip() if h else ''
    w = part.find('chapter-content-wrapper')
    body = part[w:] if w >= 0 else part
    body = body[body.find('>') + 1:]
    # leave out notes, footnotes and line numbers
    body = re.sub(r'<span class="footnote">.*?</span>', '', body, flags=re.S)
    body = re.sub(r'<p class="(?:note|footnote|signature)[^"]*">.*?</p>', '', body, flags=re.S)
    body = re.sub(r'<td class="right">.*?</td>', '', body, flags=re.S)
    body = re.sub(r'<br\s*/?>', '\n', body)
    body = re.sub(r'<h(\d)[^>]*>(.*?)</h\1>', lambda m: '\n\n§ ' + re.sub(r'\s+', ' ', m.group(2)).strip() + '\n\n', body, flags=re.S)
    body = re.sub(r'</p>|</tr>|<table[^>]*>|</table>', '\n\n', body)
    text = html.unescape(re.sub(r'<[^>]+>', '', body))
    lines, out = [l.strip() for l in text.split('\n')], []
    for l in lines:
        if l or (out and out[-1]):
            out.append(l)
    while out and not out[-1]:
        out.pop()
    out = [l for l in out if l not in ('*', '* * *', '***')]
    while out and not out[-1]:
        out.pop()
    return heading, out


def fetch(key, force=False):
    path, translator = BOOKS[key]
    f = os.path.join(OUT, key + '.json')
    if os.path.exists(f) and not force:
        print(f'{key}: cached', flush=True)
        return
    toc = get(BASE + path + '/')
    if not toc:
        print(f'{key}: table of contents not reachable', flush=True)
        return
    nums = sorted(set(int(x) for x in re.findall(re.escape('/authors/' + path) + r'/chapter/(\d+)', toc)))
    chapters = []
    for n in nums:
        page = get(f'{BASE}{path}/chapter/{n}/')
        if page is None:
            print(f'{key}: chapter {n} missing, stopping', flush=True)
            return
        h, x = chapter(page)
        chapters.append({'i': n, 'h': h, 'x': x})
        time.sleep(0.6)
    os.makedirs(OUT, exist_ok=True)
    json.dump({'url': BASE + path + '/', 'translator': translator, 'chapters': chapters}, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(f'{key}: {len(chapters)} chapters', flush=True)


if __name__ == '__main__':
    force = '--force' in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith('--')]
    for k in BOOKS:
        if not only or k in only:
            fetch(k, force)
