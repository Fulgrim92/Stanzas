#!/usr/bin/env python3
"""Fetch poems (and selected prose works) from Wikisource, verbatim, into sources/wikisource/.

Each author's result is cached as one JSON file in the repo so the library build
does not have to crawl again. Runs on GitHub Actions in parallel groups:

    python tools/wikisource.py --group 3 --groups 8
    python tools/wikisource.py --only "Friedrich Hölderlin"

The text comes from the rendered page (action=parse), so poems that are
transcluded from scanned pages are included. Footnotes, page numbers, line
numbers and edit links are removed; nothing else is changed.
"""
import argparse, html, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from html.parser import HTMLParser

OUT = 'sources/wikisource'
UA = {'User-Agent': 'StanzaLibraryBuilder/1.0 (private reading app; https://github.com/Fulgrim92/Stanzas)'}

# author, language, start pages, page cap, mode ('poems' or 'prose'), default category, kind
AUTHORS = [
    ('Johann Wolfgang von Goethe', 'de', ['Johann Wolfgang von Goethe'], 1300, 'poems', 'Nature', 'Gedicht'),
    ('Friedrich Hölderlin', 'de', ['Friedrich Hölderlin'], 600, 'poems', 'Philosophy', 'Gedicht'),
    ('Joseph von Eichendorff', 'de', ['Joseph von Eichendorff'], 600, 'poems', 'Nature', 'Gedicht'),
    ('Eduard Mörike', 'de', ['Eduard Mörike'], 500, 'poems', 'Nature', 'Gedicht'),
    ('Friedrich Schiller', 'de', ['Friedrich Schiller'], 700, 'poems', 'Philosophy', 'Gedicht'),
    ('Rainer Maria Rilke', 'de', ['Rainer Maria Rilke'], 500, 'poems', 'Philosophy', 'Gedicht'),
    ('Novalis', 'de', ['Novalis'], 300, 'poems', 'Philosophy', 'Gedicht'),
    ('Heinrich Heine', 'de', ['Heinrich Heine'], 700, 'poems', 'Love', 'Gedicht'),
    ('Friedrich Nietzsche', 'de', ['Friedrich Nietzsche'], 300, 'poems', 'Philosophy', 'Gedicht'),
    ('Friedrich Rückert', 'de', ['Friedrich Rückert'], 600, 'poems', 'Love', 'Gedicht'),
    ('Annette von Droste-Hülshoff', 'de', ['Annette von Droste-Hülshoff'], 500, 'poems', 'Nature', 'Gedicht'),
    ('Theodor Storm', 'de', ['Theodor Storm'], 400, 'poems', 'Nature', 'Gedicht'),
    ('Theodor Fontane', 'de', ['Theodor Fontane'], 500, 'poems', 'Philosophy', 'Gedicht'),
    ('Conrad Ferdinand Meyer', 'de', ['Conrad Ferdinand Meyer'], 400, 'poems', 'Philosophy', 'Gedicht'),
    ('Nikolaus Lenau', 'de', ['Nikolaus Lenau'], 400, 'poems', 'Nature', 'Gedicht'),
    ('Matthias Claudius', 'de', ['Matthias Claudius'], 400, 'poems', 'Philosophy', 'Gedicht'),
    ('Clemens Brentano', 'de', ['Clemens Brentano'], 400, 'poems', 'Love', 'Gedicht'),
    ('Ludwig Uhland', 'de', ['Ludwig Uhland'], 400, 'poems', 'Nature', 'Gedicht'),
    ('Christian Morgenstern', 'de', ['Christian Morgenstern'], 400, 'poems', 'Philosophy', 'Gedicht'),
    ('Georg Heym', 'de', ['Georg Heym'], 300, 'poems', 'Nature', 'Gedicht'),
    ('Hugo von Hofmannsthal', 'de', ['Hugo von Hofmannsthal'], 300, 'poems', 'Philosophy', 'Gedicht'),
    ('Friedrich Gottlieb Klopstock', 'de', ['Friedrich Gottlieb Klopstock'], 300, 'poems', 'Philosophy', 'Ode'),
    ('Francesco Petrarca', 'it', ['Canzoniere (Rerum vulgarium fragmenta)'], 450, 'poems', 'Love', 'Sonetto'),
    ('Giacomo Leopardi', 'it', ['Autore:Giacomo Leopardi'], 300, 'poems', 'Philosophy', 'Canto'),
    ('Ugo Foscolo', 'it', ['Autore:Ugo Foscolo'], 200, 'poems', 'Philosophy', 'Sonetto'),
    ('Victor Hugo', 'fr', ['Les Contemplations', 'Les Feuilles d’automne', 'Les Rayons et les Ombres'], 600, 'poems', 'Philosophy', 'Poème'),
    ('Paul Verlaine', 'fr', ['Auteur:Paul Verlaine'], 400, 'poems', 'Love', 'Poème'),
    ('Gérard de Nerval', 'fr', ['Auteur:Gérard de Nerval'], 200, 'poems', 'Philosophy', 'Poème'),
    ('Alphonse de Lamartine', 'fr', ['Méditations poétiques'], 200, 'poems', 'Nature', 'Poème'),
    ('Pierre de Ronsard', 'fr', ['Auteur:Pierre de Ronsard'], 400, 'poems', 'Love', 'Sonnet'),
    ('Stéphane Mallarmé', 'fr', ['Auteur:Stéphane Mallarmé'], 200, 'poems', 'Philosophy', 'Poème'),
    ('John Keats', 'en', ['Author:John Keats'], 400, 'poems', 'Nature', 'Poem'),
    ('William Wordsworth', 'en', ['Author:William Wordsworth'], 700, 'poems', 'Nature', 'Poem'),
    ('Samuel Taylor Coleridge', 'en', ['Author:Samuel Taylor Coleridge'], 400, 'poems', 'Nature', 'Poem'),
    ('John Milton', 'en', ['Author:John Milton'], 300, 'poems', 'Philosophy', 'Poem'),
    ('George Herbert', 'en', ['Author:George Herbert'], 300, 'poems', 'Philosophy', 'Poem'),
    ('Andrew Marvell', 'en', ['Author:Andrew Marvell'], 200, 'poems', 'Love', 'Poem'),
    ('Seneca', 'en-tr', ['Moral letters to Lucilius'], 200, 'prose', 'Philosophy', 'Epistula'),
    ('Albert Einstein', 'de', ['Albert Einstein', 'Zur Elektrodynamik bewegter Körper', 'Über die spezielle und die allgemeine Relativitätstheorie', 'Geometrie und Erfahrung', 'Äther und Relativitätstheorie', 'Die Grundlage der allgemeinen Relativitätstheorie', 'Ist die Trägheit eines Körpers von seinem Energieinhalt abhängig?'], 200, 'prose', 'Nature', 'Abschnitt'),
    ('Henri Bergson', 'fr', ['Auteur:Henri Bergson'], 500, 'prose', 'Philosophy', 'Passage'),
    ('Alfred North Whitehead', 'en', ['Author:Alfred North Whitehead'], 150, 'prose', 'Philosophy', 'Passage'),
]

SKIP_CLASS = re.compile(r'(pagenum|pagenumber|page-?num|seitenzahl|reference|noprint|editsection|ws-noexport|linenum|zeilennummer|verszahl|lineno|mw-cite|sisitem|ws-summary|navbox|metadata|textdaten|header|footer|toc)', re.I)


def get_json(api, params, tries=5):
    url = api + '?' + urllib.parse.urlencode(dict(params, format='json', formatversion=2, maxlag=5))
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                d = json.loads(r.read())
            if 'error' in d and d['error'].get('code') == 'maxlag':
                time.sleep(5)
                continue
            return d
        except urllib.error.HTTPError as e:
            last = e
            time.sleep((30 if e.code == 429 else 3) * (i + 1))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f'{url}: {last}')


def fold(s):
    s = unicodedata.normalize('NFKD', s.lower())
    return ''.join(c for c in s if not unicodedata.combining(c))


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', fold(s)).strip('-')


VOID = {'br', 'img', 'hr', 'wbr', 'input', 'meta', 'link', 'area', 'base', 'col', 'source'}


class Extract(HTMLParser):
    """Collect poem blocks and headings in document order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []          # (tag, skip, poem)
        self.events = []         # ('h', text) | ('poem', lines) | ('p', text)
        self.buf = None          # current poem lines
        self.cur = ''            # current line in poem
        self.head = None
        self.para = None
        self.links = []

    def skipping(self):
        return any(s for _, s, _ in self.stack)

    def in_poem(self):
        return any(p for _, _, p in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get('class', '') or ''
        pagelink = False
        if tag == 'a' and a.get('href', '').startswith('/wiki/'):
            target = urllib.parse.unquote(a['href'][6:].split('#')[0]).replace('_', ' ')
            pagelink = bool(re.match(r'^(Seite|Page|Pagina|Página|Index|Indice|Livre):', target))
            if not self.skipping() and not re.match(r'^[^ ]{2,20}:', target):
                self.links.append(target)
        if tag in ('br', 'img', 'hr', 'wbr', 'input', 'meta', 'link'):
            if tag == 'br' and self.buf is not None and not self.skipping():
                if self.cur.strip() or (self.buf and self.buf[-1].strip()):
                    self.buf.append(self.cur)
                self.cur = ''
                self.nl = 0
            return
        skip = pagelink or bool(SKIP_CLASS.search(cls)) or tag in ('sup', 'style', 'script') or a.get('style', '').replace(' ', '').find('display:none') >= 0
        poem = 'poem' in cls.split()
        if re.search(r'pagenum|pagenumber', cls, re.I):
            if self.buf is None:
                self.events.append(('pb', None))
            elif not any(l.strip() for l in self.buf) and not self.cur.strip():
                self.starts_pb = True
        if poem and self.buf is None and not self.skipping():
            self.buf, self.cur = [], ''
            self.starts_pb = False
        if tag in ('h2', 'h3', 'h4', 'h5', 'b', 'strong', 'big') and not self.skipping() and self.buf is None and self.head is None:
            self.head = ''
        if tag == 'p' and not self.skipping() and self.buf is None:
            self.para = ''
        self.stack.append((tag, skip, poem))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID or not any(t == tag for t, _, _ in self.stack):
            return
        while self.stack:
            t, skip, poem = self.stack.pop()
            if poem and self.buf is not None and not self.in_poem():
                if self.cur.strip():
                    self.buf.append(self.cur)
                self.events.append(('poem', self.buf, getattr(self, 'starts_pb', False)))
                self.buf, self.cur = None, ''
            if t == 'p' and self.buf is not None and not self.skipping():
                if self.cur.strip():
                    self.buf.append(self.cur)
                if self.buf and self.buf[-1].strip():
                    self.buf.append('')
                self.cur = ''
                self.nl = 0
            if t == 'p' and self.para is not None and self.buf is None:
                if self.para.strip():
                    self.events.append(('p', self.para.strip()))
                self.para = None
            if t in ('h2', 'h3', 'h4', 'h5', 'b', 'strong', 'big') and self.head is not None and t == tag:
                hv = re.sub(r'\s+', ' ', self.head).strip()
                if hv and len(hv) <= 90:
                    self.events.append(('h', hv))
                self.head = None
            if t == tag:
                break

    def handle_data(self, data):
        if self.skipping():
            return
        if self.buf is not None:
            parts = data.split('\n')
            for i, part in enumerate(parts):
                if i > 0:
                    # a newline in the source ends the line; two in a row mark a stanza break
                    if self.cur.strip():
                        self.buf.append(self.cur)
                        self.cur = ''
                        self.nl = 1
                    else:
                        self.nl = getattr(self, 'nl', 0) + 1
                        if self.nl == 2 and self.buf and self.buf[-1].strip():
                            self.buf.append('')
                self.cur += part
                if part.strip():
                    self.nl = 0
        elif self.head is not None:
            self.head += data
            if self.para is not None:
                self.para += data.replace('\n', ' ')
        elif self.para is not None:
            self.para += data.replace('\n', ' ')


JUNK_HEAD = re.compile(r'^(hilfe|textdaten|inhalt|anmerkung|fußnote|fussnote|quelle|index|navigation|sommaire|notes?|indice|contents|editions?|versions?|see also|siehe auch|sources?|bearbeitungsstand|korrigiert|fertig|unkorrigiert)\b', re.I)


def poems_from(html_text, page):
    ex = Extract()
    ex.feed(html_text)
    out, title, pending = [], None, None
    base = re.sub(r'\s*\([^)]*\)\s*$', '', page.split('/')[-1]).strip()
    last_kind, pb = None, False
    for ev in ex.events:
        kind, val = ev[0], ev[1]
        if kind == 'pb':
            pb = True
            continue
        if kind == 'h':
            hv = re.sub(r'\[.*?\]', '', val).strip()
            if re.search(r'[^\W\d_]', hv) and not JUNK_HEAD.match(hv):
                pending = hv
                last_kind = 'h'
        elif kind == 'poem':
            lines = [re.sub(r'^\s*\[\d+\]\s*', '', l.replace('\xa0', ' ')).rstrip() for l in val]
            while lines and not lines[-1].strip():
                lines.pop()
            while lines and not lines[0].strip():
                lines.pop(0)
            if not any(l.strip() for l in lines):
                continue
            if out and last_kind == 'poem' and (pb or ev[2]):
                out[-1]['lines'] += [''] + lines        # poem continues across a page break
            else:
                first = next((l.strip() for l in lines if l.strip()), '')
                untitled = not pending and out and last_kind == 'poem'
                out.append({'title': pending or (first.rstrip(',;:') if untitled else base), 'lines': lines})
                pending = None
            last_kind, pb = 'poem', False
    return out, ex


def prose_from(html_text, page):
    ex = Extract()
    ex.feed(html_text)
    paras = [ev[1] for ev in ex.events if ev[0] == 'p' and len(ev[1]) > 40]
    return paras, ex


FIELD = {'de': r'Autor', 'fr': r'Auteur', 'it': r'Autore', 'en': r'by'}


def author_ok(html_text, author, parent_ok, lang, page_title=''):
    plain = html.unescape(re.sub(r'<[^>]+>', '\n', html_text[:30000]))
    plain = re.sub(r'\n\s*\n+', '\n', plain)
    sn = fold(author.split()[-1])
    m = re.search(r'(?:^|\n)\s*' + FIELD.get(lang.split('-')[0], 'Autor') + r'\s*:?\s*\n?\s*([^\n]{3,90})', plain[:6000])
    head = fold(plain[:4000])
    if m and len(m.group(1)) < 70 and re.search(r'[A-ZÄÖÜ][a-zäöüß]+ [A-ZÄÖÜ]', m.group(1)) and sn not in fold(m.group(1)) and sn not in head:
        return False                      # another named author
    if m and sn in fold(m.group(1)):
        return True
    if lang.startswith('de') and m and not parent_ok:
        return False
    if parent_ok:
        return True
    # no author field: only trust pages whose own title names the author
    return sn in fold(page_title) if page_title else sn in head


WORKS = re.compile(r'^(Gedichte|Neue Gedichte|Lieder|Balladen|Sonette|Elegien|Oden|Hymnen|Epigramme|Xenien|West-östlicher Divan|Buch der Lieder|Romanzero|Das Stunden|Das Buch der Bilder|Duineser|Die Sonette an Orpheus|Galgenlieder)', re.I)


def poems_found(ex):
    return any(ev[0] == 'poem' for ev in ex.events)


FROM_CAT = set()


def crawl(author, lang, starts, cap, mode):
    api = f'https://{lang.split("-")[0]}.wikisource.org/w/api.php'
    seen, queue, items = set(), [], []
    sn = fold(author.split()[-1])
    if lang == 'de':
        # works by the author are filed in the author's category; articles about them are not
        cats, ncat = ['Kategorie:' + author], 0
        while cats and ncat < 25:
            c = cats.pop(0)
            ncat += 1
            cont = {}
            while True:
                try:
                    d = get_json(api, {'action': 'query', 'list': 'categorymembers', 'cmtitle': c, 'cmlimit': 'max', 'cmnamespace': '0|14', **cont})
                except Exception as e:  # noqa: BLE001
                    print('  ! category', c, e, flush=True)
                    break
                for m in d.get('query', {}).get('categorymembers', []):
                    if m['ns'] == 14 and ncat < 25 and sn in fold(m['title']):
                        cats.append(m['title'])
                    elif m['ns'] == 0:
                        queue.append((m['title'], 1, False))
                        FROM_CAT.add(m['title'])
                cont = d.get('continue') or {}
                if not cont:
                    break
        print(f'  {author}: {len(queue)} pages in {ncat} categories', flush=True)
    for st in starts:
        try:
            d = get_json(api, {'action': 'query', 'prop': 'links', 'titles': st, 'plnamespace': 0, 'pllimit': 'max'})
        except Exception as e:  # noqa: BLE001
            print('  ! start', st, e, flush=True)
            continue
        pages = d.get('query', {}).get('pages', [])
        links = [l['title'] for p in pages for l in p.get('links', [])]
        cont = d.get('continue')
        while cont:
            d = get_json(api, {'action': 'query', 'prop': 'links', 'titles': st, 'plnamespace': 0, 'pllimit': 'max', **cont})
            links += [l['title'] for p in d.get('query', {}).get('pages', []) for l in p.get('links', [])]
            cont = d.get('continue')
        if ':' not in st:
            queue.append((st, 0, False))
        if lang == 'de':
            links = [l for l in links if re.search(r'\([^)]*' + re.escape(sn), fold(l)) or WORKS.match(l)]
        queue += [(l, 1, False) for l in links]
    t0, fetched = time.time(), 0
    while queue and fetched < cap:
        page, depth, parent_ok = queue.pop(0)
        if page in seen:
            continue
        seen.add(page)
        try:
            d = get_json(api, {'action': 'parse', 'page': page, 'prop': 'text|revid', 'disableeditsection': 1, 'disabletoc': 1})
        except Exception as e:  # noqa: BLE001
            print('  ! parse', page, e, flush=True)
            continue
        fetched += 1
        p = d.get('parse') or {}
        h = p.get('text') or ''
        if DEBUG and 'class="poem"' in h and DEBUG_SAVED[0] < DEBUG:
            DEBUG_SAVED[0] += 1
            os.makedirs(OUT + '/debug', exist_ok=True)
            open(f'{OUT}/debug/{slug(author)}-{DEBUG_SAVED[0]}.html', 'w', encoding='utf-8').write(h[:60000])
            if DEBUG_SAVED[0] >= DEBUG:
                break
        if not h:
            continue
        ok = author_ok(h, author, parent_ok, lang, page if depth > 0 and not parent_ok else '')
        if mode == 'poems':
            poems, ex = poems_from(h, page)
            if ok:
                for po in poems:
                    items.append({'page': page, 'revid': p.get('revid'), 'title': po['title'], 'lines': po['lines'], 'cat': page in FROM_CAT or parent_ok})
        else:
            paras, ex = prose_from(h, page)
            if ok and len(paras) >= 1 and ('/' in page or page in FROM_CAT or page in starts):
                items.append({'page': page, 'revid': p.get('revid'), 'title': page.split('/')[-1], 'lines': [x for para in paras for x in (para, '')][:-1]})
        # follow subpages of index pages, and work pages linked from the author page
        if depth < 3 and ok:
            links = [l for l in dict.fromkeys(ex.links) if l not in seen and l != page]
            subs = [l for l in links if l.startswith(page + '/')]
            queue[0:0] = [(l, depth + 1, True) for l in subs]
            if depth < 2 and lang != 'de' and not (mode == 'poems' and poems_found(ex)):
                others = [l for l in links if not l.startswith(page + '/')][:250]
                queue += [(l, depth + 1, False) for l in others]
        time.sleep(0.5)
    print(f'  {author}: {fetched} pages read, {len(items)} texts in {time.time() - t0:.0f}s', flush=True)
    return items


DEBUG = 0
DEBUG_SAVED = [0]


def main():
    global DEBUG
    ap = argparse.ArgumentParser()
    ap.add_argument('--group', type=int, default=0)
    ap.add_argument('--groups', type=int, default=1)
    ap.add_argument('--only', default='')
    ap.add_argument('--debug', type=int, default=0)
    a = ap.parse_args()
    DEBUG = a.debug
    os.makedirs(OUT, exist_ok=True)
    todo = [x for i, x in enumerate(AUTHORS) if i % a.groups == a.group]
    if a.only:
        todo = [x for x in AUTHORS if x[0] == a.only]
    for author, lang, starts, cap, mode, cat, kind in todo:
        print('==', author, lang, flush=True)
        try:
            items = crawl(author, lang, starts, cap, mode)
        except Exception as e:  # noqa: BLE001
            print('  ! failed:', repr(e), flush=True)
            continue
        if DEBUG:
            DEBUG_SAVED[0] = 0
            continue
        if not items:
            continue
        with open(os.path.join(OUT, slug(author) + ('-' + lang if lang != 'de' else '') + '.json'), 'w', encoding='utf-8') as fh:
            json.dump({'author': author, 'lang': lang, 'mode': mode, 'cat': cat, 'kind': kind, 'starts': starts,
                       'fetched': time.strftime('%Y-%m-%d'), 'items': items}, fh, ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
