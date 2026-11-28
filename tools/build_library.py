#!/usr/bin/env python3
"""Build the Stanza library from public-domain sources, verbatim.

Runs on GitHub Actions (needs internet). Every text comes straight from its
source file: nothing is typed in by hand. Units are whole poems, cantos,
aphorisms, letters or chapters, so each passage keeps its full context.

Sources
  PoetryDB      poetrydb.org (Project Gutenberg texts of English poets)
  Gutenberg     gutenberg.org books found via gutendex.com
  Perseus       github.com/PerseusDL canonical Greek and Latin TEI texts

Output
  library/index.json        version, list of shards with hash and count
  library/<slug>.json       one array of items per author
  library/build-log.txt     what was found, kept and skipped
"""
import hashlib, json, os, re, subprocess, sys, time, unicodedata, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

OUT = 'library'
UA = {'User-Agent': 'StanzaLibraryBuilder/1.0 (private reading app; github.com/Fulgrim92/Stanzas)'}
LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    LOG.append(s)


TOKEN = os.environ.get('GITHUB_TOKEN', '')


def get(url, tries=3, as_json=False, timeout=60, auth=False):
    last = None
    for i in range(tries):
        try:
            h = dict(UA)
            if auth and TOKEN:
                h['Authorization'] = 'Bearer ' + TOKEN
                h['Accept'] = 'application/vnd.github+json'
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            return json.loads(data) if as_json else data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f'{url}: {last}')


def fold(s):
    s = unicodedata.normalize('NFKD', s.lower())
    return ''.join(c for c in s if not unicodedata.combining(c))


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', fold(s)).strip('-')


# ---------------------------------------------------------------- categories
STEMS = {
    'Love': ['love', 'lov', 'belov', 'kiss', 'lips', 'lover', 'darling', 'desire', 'passion', 'bride', 'sweetheart', 'embrace', 'adore',
             'lieb', 'kuss', 'küss', 'geliebt', 'herz', 'sehnsucht', 'braut',
             'amor', 'amour', 'aim', 'amant', 'baiser', 'cœur', 'coeur', 'cuor', 'cor ', 'bacio', 'baci', 'amat', 'basia', 'puella'],
    'Nature': ['sea', 'sky', 'tree', 'flower', 'rose', 'sun', 'moon', 'star', 'river', 'wind', 'rain', 'spring', 'summer', 'autumn', 'winter',
               'bird', 'field', 'mountain', 'hill', 'wood', 'forest', 'leaf', 'leaves', 'cloud', 'dawn', 'meadow', 'grass', 'snow', 'wave', 'ocean', 'garden', 'lark', 'nightingale',
               'meer', 'himmel', 'baum', 'blume', 'blüt', 'blut', 'sonne', 'mond', 'stern', 'fluss', 'strom', 'wald', 'berg', 'wiese', 'wolk', 'frühling', 'fruhling', 'herbst', 'vogel', 'vögel', 'nachtigall', 'garten', 'quell', 'bach',
               'mer', 'ciel', 'fleur', 'soleil', 'lune', 'étoile', 'mare', 'cielo', 'fiore', 'sole', 'luna', 'stella', 'selva', 'bosco', 'monte', 'onda', 'nubes', 'silva', 'flumen', 'ver '],
}


def categorise(text, default):
    words = re.findall(r"[^\W\d_]+", text.lower())
    n = max(len(words), 1)
    scores = {}
    for cat, stems in STEMS.items():
        hits = 0
        for w in words:
            for st in stems:
                if w.startswith(st.strip()):
                    hits += 1
                    break
        scores[cat] = (hits, hits * 100.0 / n)
    picked = [c for c, (h, d) in sorted(scores.items(), key=lambda kv: -kv[1][1]) if h >= 2 and d >= 1.6]
    return picked or [default]


# ---------------------------------------------------------------- famous lists (titles or first lines, matched loosely)
FAMOUS = {
    'William Shakespeare': ['sonnet 18', 'sonnet 29', 'sonnet 30', 'sonnet 55', 'sonnet 60', 'sonnet 73', 'sonnet 94', 'sonnet 106', 'sonnet 116', 'sonnet 129', 'sonnet 130', 'sonnet 138', 'sonnet 144', 'sonnet 147',
                            'shall i compare thee', 'when, in disgrace', "that time of year", 'let me not to the marriage', 'my mistress\' eyes'],
    'William Blake': ['the tyger', 'the tiger', 'the lamb', 'london', 'the sick rose', 'a poison tree', 'the chimney sweeper', 'holy thursday', 'the divine image', 'infant joy', 'the garden of love', 'auguries of innocence', 'the clod and the pebble', 'ah! sun-flower', 'introduction'],
    'William Wordsworth': ['i wandered lonely', 'daffodils', 'tintern abbey', 'westminster bridge', 'the world is too much with us', 'intimations of immortality', 'she dwelt among', 'a slumber did my spirit', 'lines written in early spring', 'the solitary reaper', 'surprised by joy', 'london, 1802', 'my heart leaps up', 'the tables turned', 'it is a beauteous evening'],
    'John Keats': ['ode to a nightingale', 'ode on a grecian urn', 'to autumn', 'ode on melancholy', 'bright star', 'la belle dame', 'chapman', 'when i have fears', 'ode to psyche', 'endymion', 'the eve of st. agnes', 'ode on indolence'],
    'Percy Bysshe Shelley': ['ozymandias', 'ode to the west wind', 'to a skylark', "love's philosophy", 'mont blanc', 'music, when soft voices', 'one word is too often', 'the cloud', 'hymn to intellectual beauty', 'adonais', 'england in 1819', 'the indian serenade', 'to the moon', 'mutability'],
    'Lord Byron': ['she walks in beauty', "so we'll go no more", 'when we two parted', 'darkness', 'sennacherib', 'prometheus', 'there be none of beauty', 'on this day i complete', 'stanzas for music', 'the prisoner of chillon'],
    'Emily Dickinson': ['because i could not stop', 'hope is the thing', 'i heard a fly buzz', "there's a certain slant", "i'm nobody", 'success is counted sweetest', 'the soul selects', 'wild nights', 'a bird came down', 'i felt a funeral', 'tell all the truth', 'my life closed twice', 'the brain is wider', 'after great pain', 'i taste a liquor', 'this is my letter to the world', 'a narrow fellow', 'i never saw a moor', 'if i can stop one heart', "i'm nobody! who are you", 'much madness is divinest sense', 'i dwell in possibility'],
    'Alfred Lord Tennyson': ['ulysses', 'crossing the bar', 'the lady of shalott', 'break, break, break', 'tears, idle tears', 'the eagle', 'the charge of the light brigade', 'in memoriam', 'tithonus', 'the kraken', 'mariana', 'now sleeps the crimson petal', 'the lotos-eaters', 'come into the garden'],
    'Walt Whitman': ['o captain', 'when lilacs last', 'song of myself', 'i hear america singing', 'a noiseless patient spider', "learn'd astronomer", 'crossing brooklyn ferry', 'out of the cradle', 'i sing the body electric', 'miracles', 'o me! o life', 'beat! beat! drums', 'the voice of the rain'],
    'John Donne': ['death, be not proud', 'death be not proud', 'the sun rising', 'the sunne rising', 'the flea', 'forbidding mourning', 'the good-morrow', 'the canonization', 'batter my heart', 'the ecstasy', 'air and angels', 'go and catch a falling star', 'the relic', 'a hymn to god the father', 'the anniversary'],
    'Elizabeth Barrett Browning': ['how do i love thee', 'sonnets from the portuguese', 'a musical instrument', 'grief', 'the cry of the children'],
    'Robert Browning': ['my last duchess', 'meeting at night', 'parting at morning', 'home-thoughts', 'porphyria', 'the lost leader', 'a grammarian', 'andrea del sarto', 'love among the ruins', 'two in the campagna', 'rabbi ben ezra', 'childe roland'],
    'Gerard Manley Hopkins': ['pied beauty', 'the windhover', "god's grandeur", 'spring and fall', 'as kingfishers catch fire', 'binsey poplars', 'carrion comfort', 'the starlight night', 'inversnaid', 'heaven-haven', 'felix randal', 'no worst, there is none'],
    'W. B. Yeats': ['innisfree', 'when you are old', 'the second coming', 'sailing to byzantium', 'easter, 1916', 'the wild swans at coole', 'leda and the swan', 'cloths of heaven', 'the stolen child', 'salley gardens', 'an irish airman', 'the song of wandering aengus', 'among school children', 'no second troy', 'the fiddler of dooney'],
    'John Milton': ['on his blindness', 'when i consider how my light', 'paradise lost', 'lycidas', "l'allegro", 'il penseroso', 'on his deceased wife', 'methought i saw', 'on the late massacre', 'how soon hath time'],
    'Samuel Taylor Coleridge': ['kubla khan', 'the rime of the ancient mariner', 'frost at midnight', 'this lime-tree bower', 'dejection: an ode', 'christabel', 'the eolian harp', 'work without hope'],
    'Robert Burns': ['a red, red rose', 'to a mouse', 'auld lang syne', 'to a louse', 'john anderson', 'ae fond kiss', 'a man\'s a man', 'tam o\' shanter', 'highland mary', 'my heart\'s in the highlands'],
    'Edgar Allan Poe': ['the raven', 'annabel lee', 'a dream within a dream', 'alone', 'to helen', 'the bells', 'eldorado', 'lenore', 'ulalume', 'the city in the sea', 'sonnet—to science', 'sonnet to science'],
    'Christina Rossetti': ['remember', 'mid-winter', 'goblin market', 'up-hill', 'a birthday', 'echo', 'song', 'who has seen the wind', 'in an artist\'s studio', 'a better resurrection', 'when i am dead'],
    'Andrew Marvell': ['to his coy mistress', 'the garden', 'the definition of love', 'bermudas', 'the mower', 'an horatian ode'],
    'George Herbert': ['love (iii)', 'love bade me welcome', 'the collar', 'easter wings', 'virtue', 'the pulley', 'prayer', 'redemption', 'the flower', 'jordan'],
    'Emily Bronte': ['no coward soul', 'remembrance', 'the old stoic', 'love and friendship', 'often rebuked', 'spellbound', 'the night is darkening'],
    'Matthew Arnold': ['dover beach', 'the forsaken merman', 'the scholar-gipsy', 'shakespeare', 'requiescat', 'to marguerite', 'thyrsis'],
    'Thomas Hardy': ['the darkling thrush', 'neutral tones', 'the convergence of the twain', 'the voice', 'hap', 'channel firing', 'in time of', 'the oxen', 'afterwards', 'during wind and rain'],
    'A. E. Housman': ['loveliest of trees', 'when i was one-and-twenty', 'to an athlete dying young', 'is my team ploughing', 'into my heart an air', 'with rue my heart is laden', 'terence, this is stupid stuff', 'on wenlock edge'],
    'Rudyard Kipling': ['if—', 'if-', 'recessional', 'gunga din', 'mandalay', 'the white man', 'tommy', 'the gods of the copybook', 'a smuggler\'s song'],
    'Wilfred Owen': ['dulce et decorum', 'anthem for doomed youth', 'futility', 'strange meeting', 'exposure', 'insensibility', 'the send-off', 'disabled'],
    'Henry Wadsworth Longfellow': ['a psalm of life', 'paul revere', 'the arrow and the song', 'the tide rises', 'the village blacksmith', 'snow-flakes', 'the children\'s hour', 'evangeline', 'the song of hiawatha', 'my lost youth'],
    'Ralph Waldo Emerson': ['concord hymn', 'the rhodora', 'brahma', 'days', 'each and all', 'the snow-storm', 'give all to love', 'the humble-bee'],
    'Oscar Wilde': ['the ballad of reading gaol', 'requiescat', 'impression du matin', 'helas', 'symphony in yellow', 'the harlot\'s house'],
    'Robert Herrick': ['to the virgins', 'gather ye rosebuds', 'upon julia\'s clothes', 'delight in disorder', 'to daffodils', 'corinna\'s going a-maying', 'the argument of his book'],
    'Thomas Gray': ['elegy written in a country', 'ode on a distant prospect', 'ode on the death of a favourite cat', 'sonnet on the death of richard west'],
    'John Clare': ['i am', 'first love', 'the badger', 'the nightingale\'s nest', 'clock-a-clay', 'the mores'],
    'Edmund Spenser': ['amoretti', 'one day i wrote her name', 'prothalamion', 'epithalamion'],
    'Philip Sidney': ['astrophel', 'loving in truth', 'with how sad steps', 'leave me, o love', 'my true love hath my heart'],
    'Ben Jonson': ['song: to celia', 'drink to me only', 'on my first son', 'still to be neat', 'it is not growing like a tree', 'to the memory of my beloved'],
    'Sara Teasdale': ['there will come soft rains', 'i shall not care', 'barter', 'stars', 'the look', 'august moonrise'],
    'Rupert Brooke': ['the soldier', 'the old vicarage', 'the great lover', 'peace', 'the dead'],
    'Edward Thomas': ['adlestrop', 'rain', 'the owl', 'tall nettles', 'lights out', 'old man', 'as the team\'s head-brass'],
    'Henry Vaughan': ['the retreat', 'the world', 'they are all gone', 'peace', 'the night'],
    'William Cowper': ['the poplar field', 'the castaway', 'light shining out of darkness', 'god moves in a mysterious way', 'the solitude of alexander selkirk'],
    'Alexander Pope': ['an essay on man', 'an essay on criticism', 'ode on solitude', 'the rape of the lock', 'epistle to dr arbuthnot'],
    'Robert Louis Stevenson': ['requiem', 'my shadow', 'the land of counterpane', 'from a railway carriage', 'the vagabond', 'windy nights'],
    'Paul Laurence Dunbar': ['we wear the mask', 'sympathy', 'i know why the caged bird', 'life', 'a negro love song'],
    'Amy Lowell': ['patterns', 'september, 1918', 'a decade', 'madonna of the evening flowers', 'the taxi'],
    'Stephen Crane': ['in the desert', 'a man said to the universe', 'war is kind', 'i saw a man pursuing the horizon', 'black riders'],
    'Lewis Carroll': ['jabberwocky', 'the walrus and the carpenter', 'you are old, father william', 'the hunting of the snark', 'how doth the little crocodile'],
    'Edward Lear': ['the owl and the pussy-cat', 'the jumblies', 'the dong with a luminous nose', 'the pobble who has no toes'],
    'Walter Scott': ['lochinvar', 'breathes there the man', 'proud maisie', 'the lady of the lake', 'marmion'],
    'Johann Wolfgang von Goethe': ['erlkönig', 'erlkonig', 'prometheus', 'ganymed', 'heidenröslein', 'heidenroslein', 'mailied', 'willkommen und abschied', 'gefunden', 'wandrers nachtlied', 'ein gleiches', 'an den mond', 'selige sehnsucht', 'der zauberlehrling', 'mignon', 'grenzen der menschheit', 'das göttliche', 'das gottliche', 'gingo biloba', 'ginkgo biloba', 'nähe des geliebten', 'nahe des geliebten', 'der fischer', 'der könig in thule', 'der konig in thule'],
    'Heinrich Heine': ['ich weiß nicht, was soll es bedeuten', 'ich weiss nicht, was soll es bedeuten', 'ein fichtenbaum', 'du bist wie eine blume', 'im wunderschönen monat mai', 'im wunderschonen monat mai', 'auf flügeln des gesanges', 'auf flugeln des gesanges', 'die grenadiere', 'ein jüngling liebt ein mädchen', 'ein jungling liebt ein madchen', 'aus meinen tränen sprießen', 'die rose, die lilie', 'das meer erglänzte', 'leise zieht durch mein gemüt', 'nachtgedanken', 'die lorelei'],
    'Rainer Maria Rilke': ['der panther', 'herbsttag', 'herbst', 'archaïscher torso', 'archaischer torso', 'das karussell', 'ich lebe mein leben in wachsenden ringen', 'liebes-lied', 'der schwan', 'römische fontäne', 'romische fontane', 'die flamingos', 'der ball', 'blaue hortensie', 'erste elegie', 'wer, wenn ich schriee'],
    'Friedrich Hölderlin': ['hälfte des lebens', 'halfte des lebens', 'an die parzen', 'hyperions schicksalslied', 'brod und wein', 'brot und wein', 'patmos', 'der neckar', 'abendphantasie', 'andenken', 'heidelberg', 'da ich ein knabe war', 'die eichbäume', 'lebenslauf', 'sokrates und alcibiades', 'menons klagen um diotima'],
    'Joseph von Eichendorff': ['mondnacht', 'sehnsucht', 'der frohe wandersmann', 'wem gott will rechte gunst', 'wünschelrute', 'wunschelrute', 'schläft ein lied', 'abschied', 'zwielicht', 'in einem kühlen grunde', 'das zerbrochene ringlein', 'lockung', 'weihnachten', 'nachts', 'im abendrot'],
    'Friedrich Schiller': ['an die freude', 'die bürgschaft', 'die burgschaft', 'das lied von der glocke', 'der handschuh', 'nänie', 'nanie', 'der taucher', 'die götter griechenlandes', 'die worte des glaubens', 'hoffnung', 'das ideal und das leben', 'der ring des polykrates', 'die kraniche des ibykus'],
    'Eduard Mörike': ["er ist's", 'er ists', 'septembermorgen', 'um mitternacht', 'gebet', 'auf eine lampe', 'verborgenheit', 'das verlassene mägdlein', 'in der frühe', 'denk es, o seele', 'im frühling'],
    'Novalis': ['hymnen an die nacht', 'wenn nicht mehr zahlen und figuren'],
    'Georg Trakl': ['grodek', 'verklärter herbst', 'verklarter herbst', 'ein winterabend', 'der herbst des einsamen', 'im winter', 'de profundis', 'helian', 'sebastian im traum', 'abendlied'],
    'Charles Baudelaire': ["l'albatros", 'correspondances', 'harmonie du soir', "l'invitation au voyage", 'spleen', 'recueillement', 'à une passante', 'a une passante', 'élévation', 'elevation', 'hymne à la beauté', 'le chat', 'une charogne', 'au lecteur', 'le voyage', 'enivrez-vous', "l'homme et la mer", 'les phares', 'la vie antérieure'],
    'Giacomo Leopardi': ["l'infinito", 'a silvia', 'alla luna', 'il sabato del villaggio', 'la ginestra', 'canto notturno', 'la sera del dì di festa', 'a se stesso', 'le ricordanze', 'il passero solitario', 'la quiete dopo la tempesta'],
    'Francesco Petrarca': ['solo et pensoso', 'solo e pensoso', "erano i capei d'oro", 'chiare, fresche et dolci acque', 'chiare, fresche e dolci', 'benedetto sia', "voi ch'ascoltate", 'pace non trovo', "la vita fugge"],
    'Dante Alighieri': ['inferno, canto i', 'inferno, canto iii', 'inferno, canto v', 'inferno, canto xxvi', 'inferno, canto xxxiii', 'inferno, canto xxxiv', 'purgatorio, canto i', 'purgatorio, canto xxx', 'paradiso, canto i', 'paradiso, canto xxxiii'],
    'Friedrich Nietzsche': ['fröhliche wissenschaft 125', 'fröhliche wissenschaft 341', 'fröhliche wissenschaft 276', 'fröhliche wissenschaft 290', 'fröhliche wissenschaft 108', 'jenseits von gut und böse 146', 'jenseits von gut und böse 68', 'von den drei verwandlungen', 'vom lesen und schreiben', 'zarathustra\'s vorrede', 'das trunkne lied', 'vom wege des schaffenden', 'von der schenkenden tugend', 'götzen-dämmerung, sprüche und pfeile 8'],
    'Laozi': ['第一章', '第八章', '第十一章', '第三十三章', '第六十四章', '第七十六章', '第八十一章'],
    'François de La Rochefoucauld': ['maxime 26', 'maxime 89', 'maxime 218', 'maxime 276', 'maxime 304', 'maxime 31', 'maxime 19'],
    'Blaise Pascal': ['pensée 277', 'pensée 347', 'pensée 139', 'pensée 72', 'pensée 206', 'pensée 233'],
    'Marcus Aurelius': ['2.1', '4.3', '4.49', '5.1', '6.13', '7.69', '8.47', '12.36'],
    'Epictetus': ['1', '5', '8', '33'],
    'Seneca': ['epistula 1', 'epistula 7', 'epistula 28', 'epistula 47', 'epistula 2', 'epistula 18'],
    'Catullus': ['carmen 5', 'carmen 85', 'carmen 101', 'carmen 8', 'carmen 51', 'carmen 2', 'carmen 3', 'carmen 7', 'carmen 70'],
    'Horace': ['i.11', 'iii.30', 'i.9', 'ii.10', 'ii.14', 'i.38', 'iii.2', 'iv.7', 'i.4'],
    'Virgil': ['ecloga 1', 'ecloga 4', 'ecloga 10'],
    'Plato': ['38a', '29d', '40c', '21d', '30a'],
}


def is_famous(author, title, first):
    keys = FAMOUS.get(author, [])
    hay = fold(title + ' | ' + first)
    for k in keys:
        if re.search(r'(?<![\w])' + re.escape(fold(k)) + r'(?![\w])', hay):
            return True
    return False


ITEMS = {}  # author -> list


def add(author, work, title, lines, source, lang, default_cat, kind):
    lines = [l.rstrip() for l in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    # collapse runs of blank lines to one stanza break
    out = []
    for l in lines:
        if not l.strip() and out and not out[-1].strip():
            continue
        out.append(l)
    lines = out
    text = ' '.join(lines)
    if len(text.strip()) < 12:
        return False
    first = next((l for l in lines if l.strip()), '')
    key = f'{author}|{work}|{title}|{first[:60]}'
    iid = slug(author)[:18] + '-' + hashlib.sha1(key.encode()).hexdigest()[:10]
    it = {'i': iid, 'a': author, 'w': work, 't': title, 'src': source, 'l': lang,
          'c': categorise(text, default_cat), 'k': kind, 'x': lines}
    if is_famous(author, title, first):
        it['f'] = 1
    ITEMS.setdefault(author, [])
    if any(x['i'] == iid for x in ITEMS[author]):
        return False
    ITEMS[author].append(it)
    return True


def clean_line(l):
    l = l.replace('﻿', '').replace('\r', '')
    l = re.sub(r'\[(\d+|[a-z])\]', '', l)           # footnote markers
    l = re.sub(r'(?<!\w)_(\S(?:.*?\S)?)_(?!\w)', r'\1', l)  # _italics_ markup
    return l.rstrip()


# ---------------------------------------------------------------- PoetryDB
POETRYDB = [
    # (display name, tokens that must all occur in the PoetryDB author name, default category)
    ('William Shakespeare', ['shakespeare'], 'Love'),
    ('Emily Dickinson', ['dickinson'], 'Philosophy'),
    ('William Blake', ['blake'], 'Philosophy'),
    ('William Wordsworth', ['wordsworth'], 'Nature'),
    ('John Keats', ['keats'], 'Nature'),
    ('Percy Bysshe Shelley', ['percy', 'shelley'], 'Philosophy'),
    ('Lord Byron', ['byron'], 'Love'),
    ('Alfred Lord Tennyson', ['tennyson'], 'Philosophy'),
    ('Walt Whitman', ['whitman'], 'Philosophy'),
    ('John Donne', ['donne'], 'Love'),
    ('Elizabeth Barrett Browning', ['elizabeth', 'browning'], 'Love'),
    ('Robert Browning', ['robert', 'browning'], 'Philosophy'),
    ('Gerard Manley Hopkins', ['hopkins'], 'Nature'),
    ('W. B. Yeats', ['yeats'], 'Philosophy'),
    ('John Milton', ['milton'], 'Philosophy'),
    ('Samuel Taylor Coleridge', ['coleridge'], 'Nature'),
    ('Robert Burns', ['burns'], 'Love'),
    ('Edgar Allan Poe', ['poe'], 'Philosophy'),
    ('Christina Rossetti', ['christina', 'rossetti'], 'Philosophy'),
    ('Andrew Marvell', ['marvell'], 'Love'),
    ('George Herbert', ['george', 'herbert'], 'Philosophy'),
    ('Emily Bronte', ['bront'], 'Philosophy'),
    ('Matthew Arnold', ['matthew', 'arnold'], 'Philosophy'),
    ('Thomas Hardy', ['hardy'], 'Philosophy'),
    ('A. E. Housman', ['housman'], 'Nature'),
    ('Rudyard Kipling', ['kipling'], 'Philosophy'),
    ('Wilfred Owen', ['owen'], 'Philosophy'),
    ('Henry Wadsworth Longfellow', ['longfellow'], 'Philosophy'),
    ('Ralph Waldo Emerson', ['emerson'], 'Nature'),
    ('Oscar Wilde', ['wilde'], 'Love'),
    ('Robert Herrick', ['herrick'], 'Love'),
    ('Thomas Gray', ['thomas', 'gray'], 'Philosophy'),
    ('John Clare', ['clare'], 'Nature'),
    ('Edmund Spenser', ['spenser'], 'Love'),
    ('Philip Sidney', ['sidney'], 'Love'),
    ('Ben Jonson', ['jonson'], 'Love'),
    ('Sara Teasdale', ['teasdale'], 'Love'),
    ('Rupert Brooke', ['brooke'], 'Philosophy'),
    ('Edward Thomas', ['edward', 'thomas'], 'Nature'),
    ('Henry Vaughan', ['vaughan'], 'Philosophy'),
    ('William Cowper', ['cowper'], 'Philosophy'),
    ('Alexander Pope', ['pope'], 'Philosophy'),
    ('Robert Louis Stevenson', ['stevenson'], 'Nature'),
    ('Paul Laurence Dunbar', ['dunbar'], 'Philosophy'),
    ('Amy Lowell', ['amy', 'lowell'], 'Nature'),
    ('Stephen Crane', ['stephen', 'crane'], 'Philosophy'),
    ('Lewis Carroll', ['carroll'], 'Philosophy'),
    ('Edward Lear', ['lear'], 'Nature'),
    ('Walter Scott', ['walter', 'scott'], 'Nature'),
]


def kind_for(title, lines):
    t = fold(title)
    n = sum(1 for l in lines if l.strip())
    if 'sonnet' in t or (n == 14 and len(lines) <= 16):
        return 'Sonnet'
    if t.startswith('ode') or ' ode' in t:
        return 'Ode'
    if n > 120:
        return 'Long poem'
    return 'Poem'


def poetrydb():
    try:
        names = get('https://poetrydb.org/author', as_json=True)['authors']
    except Exception as e:  # noqa: BLE001
        log('PoetryDB unreachable:', e)
        return
    log(f'PoetryDB: {len(names)} authors listed')
    for display, toks, cat in POETRYDB:
        match = [n for n in names if all(t in fold(n) for t in toks)]
        if display == 'Thomas Hardy':
            match = [n for n in match if 'thomas' in fold(n)]
        if display == 'Edgar Allan Poe':
            match = [n for n in match if 'edgar' in fold(n)]
        if display == 'Robert Burns':
            match = [n for n in match if 'robert' in fold(n)]
        if display == 'Wilfred Owen':
            match = [n for n in match if 'wilfred' in fold(n)]
        if display == 'John Clare':
            match = [n for n in match if 'john' in fold(n)]
        if display == 'Alexander Pope':
            match = [n for n in match if 'alexander' in fold(n)]
        if display == 'Edward Lear':
            match = [n for n in match if 'edward' in fold(n)]
        if display == 'Rupert Brooke':
            match = [n for n in match if 'rupert' in fold(n)]
        if not match:
            log(f'  - {display}: not in PoetryDB')
            continue
        kept = 0
        for name in match:
            try:
                poems = get('https://poetrydb.org/author/' + urllib.parse.quote(name), as_json=True, tries=2, timeout=90)
            except Exception as e:  # noqa: BLE001
                log(f'  ! {display}: {e}; fetching poem by poem')
                poems = []
                try:
                    titles = get('https://poetrydb.org/author/' + urllib.parse.quote(name) + '/title', as_json=True)
                    for t in titles if isinstance(titles, list) else []:
                        try:
                            r = get('https://poetrydb.org/author,title/' + urllib.parse.quote(name) + ';' + urllib.parse.quote(t['title']), as_json=True, tries=2, timeout=40)
                            if isinstance(r, list):
                                poems += [x for x in r if x.get('title') == t['title']][:1] or r[:1]
                        except Exception:  # noqa: BLE001
                            pass
                except Exception as e2:  # noqa: BLE001
                    log(f'  ! {display}: titles failed too: {e2}')
            if not isinstance(poems, list):
                continue
            for p in poems:
                lines = [clean_line(l) for l in p.get('lines', [])]
                title = (p.get('title') or '').strip()
                if add(display, '', title, lines, 'Project Gutenberg text, via PoetryDB', 'en', cat, kind_for(title, lines)):
                    kept += 1
        log(f'  + {display} ({", ".join(match)}): {kept}')


# ---------------------------------------------------------------- Gutenberg
GUTENBERG = [
    # author, search words, language, parser, default category, kind, Gutenberg id (None = search)
    ('Dante Alighieri', 'divina commedia', 'it', 'dante', 'Philosophy', 'Canto', 1012),
    ('Friedrich Nietzsche', 'also sprach zarathustra', 'de', 'titled_prose', 'Philosophy', 'Rede', 7205),
    ('Friedrich Nietzsche', 'jenseits von gut und bose', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', 7204),
    ('Friedrich Nietzsche', 'gotzen dammerung', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', 7203),
    ('Friedrich Nietzsche', 'frohliche wissenschaft', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', None),
    ('Friedrich Nietzsche', 'menschliches allzumenschliches', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', None),
    ('Friedrich Nietzsche', 'morgenrote', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', None),
    ('François de La Rochefoucauld', 'maximes rochefoucauld', 'fr', 'aphorisms', 'Philosophy', 'Maxime', 14913),
    ('Blaise Pascal', 'pensees pascal', 'fr', 'aphorisms', 'Philosophy', 'Pensée', 29772),
    ('Laozi', '道德經', 'zh', 'daodejing', 'Philosophy', 'Kapitel', 7337),
    ('Heinrich Heine', 'buch der lieder', 'de', 'poems', 'Love', 'Gedicht', 3498),
    ('Rainer Maria Rilke', 'neue gedichte rilke', 'de', 'poems', 'Philosophy', 'Gedicht', None),
    ('Rainer Maria Rilke', 'stunden buch rilke', 'de', 'poems', 'Philosophy', 'Gedicht', None),
    ('Rainer Maria Rilke', 'buch der bilder', 'de', 'poems', 'Philosophy', 'Gedicht', None),
    ('Rainer Maria Rilke', 'duineser elegien', 'de', 'poems', 'Philosophy', 'Elegie', None),
    ('Johann Wolfgang von Goethe', 'gedichte goethe', 'de', 'poems', 'Nature', 'Gedicht', None),
    ('Johann Wolfgang von Goethe', 'west ostlicher divan', 'de', 'poems', 'Love', 'Gedicht', None),
    ('Friedrich Hölderlin', 'gedichte holderlin', 'de', 'poems', 'Philosophy', 'Gedicht', None),
    ('Joseph von Eichendorff', 'gedichte eichendorff', 'de', 'poems', 'Nature', 'Gedicht', None),
    ('Friedrich Schiller', 'gedichte schiller', 'de', 'poems', 'Philosophy', 'Gedicht', None),
    ('Eduard Mörike', 'gedichte morike', 'de', 'poems', 'Nature', 'Gedicht', None),
    ('Novalis', 'hymnen an die nacht', 'de', 'poems', 'Philosophy', 'Hymne', None),
    ('Georg Trakl', 'gedichte trakl', 'de', 'poems', 'Nature', 'Gedicht', None),
    ('Charles Baudelaire', 'fleurs du mal', 'fr', 'poems', 'Love', 'Poème', None),
    ('Paul Verlaine', 'poemes saturniens', 'fr', 'poems', 'Love', 'Poème', None),
    ('Arthur Rimbaud', 'poesies rimbaud', 'fr', 'poems', 'Nature', 'Poème', None),
    ('Giacomo Leopardi', 'canti leopardi', 'it', 'poems', 'Philosophy', 'Canto', None),
    ('Francesco Petrarca', 'canzoniere petrarca', 'it', 'poems', 'Love', 'Sonetto', None),
    ('William Wordsworth', 'lyrical ballads', 'en', 'poems', 'Nature', 'Poem', None),
    ('William Wordsworth', 'poems in two volumes', 'en', 'poems', 'Nature', 'Poem', None),
    ('John Keats', 'poems published in 1820', 'en', 'poems', 'Nature', 'Poem', None),
    ('Percy Bysshe Shelley', 'complete poetical works shelley', 'en', 'poems', 'Philosophy', 'Poem', 4800),
    ('Lord Byron', 'hebrew melodies', 'en', 'poems', 'Love', 'Poem', None),
    ('William Blake', 'songs of innocence and of experience', 'en', 'poems', 'Philosophy', 'Poem', None),
    ('William Blake', 'poetical sketches', 'en', 'poems', 'Philosophy', 'Poem', None),
    ('W. B. Yeats', 'wind among the reeds', 'en', 'poems', 'Love', 'Poem', None),
    ('W. B. Yeats', 'wild swans at coole', 'en', 'poems', 'Philosophy', 'Poem', None),
    ('W. B. Yeats', 'poems yeats', 'en', 'poems', 'Philosophy', 'Poem', None),
    ('A. E. Housman', 'shropshire lad', 'en', 'poems', 'Nature', 'Poem', None),
    ('Thomas Hardy', 'wessex poems', 'en', 'poems', 'Philosophy', 'Poem', None),
    ('Thomas Hardy', 'satires of circumstance', 'en', 'poems', 'Philosophy', 'Poem', None),
    ('Rudyard Kipling', 'barrack room ballads', 'en', 'poems', 'Philosophy', 'Poem', None),
    ('Sara Teasdale', 'rivers to the sea', 'en', 'poems', 'Love', 'Poem', None),
    ('Sara Teasdale', 'love songs teasdale', 'en', 'poems', 'Love', 'Poem', None),
    ('Gerard Manley Hopkins', 'poems of gerard manley hopkins', 'en', 'poems', 'Nature', 'Poem', None),
    ('Christina Rossetti', 'goblin market', 'en', 'poems', 'Philosophy', 'Poem', None),
]


def gutendex(search, lang):
    url = 'https://gutendex.com/books/?' + urllib.parse.urlencode({'search': search, 'languages': lang})
    try:
        res = get(url, as_json=True, tries=1, timeout=40).get('results', [])
    except Exception as e:  # noqa: BLE001
        log(f'  ! gutendex {search}: {e}')
        return None
    words = [fold(w) for w in search.split() if len(w) > 2]
    best = None
    for r in res:
        fmts = r.get('formats', {})
        txt = next((u for k, u in fmts.items() if k.startswith('text/plain') and not u.endswith('.zip')), None)
        if not txt:
            continue
        hay = fold(r.get('title', '') + ' ' + ' '.join(a.get('name', '') for a in r.get('authors', [])))
        score = sum(1 for w in words if w in hay)
        if best is None or score > best[0]:
            best = (score, r, txt)
    return best


def strip_gutenberg(raw):
    t = raw.decode('utf-8', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
    m = re.search(r'\*\*\*\s*START OF (THE|THIS) PROJECT GUTENBERG[^\n]*\n', t, re.I)
    if m:
        t = t[m.end():]
    m = re.search(r'\*\*\*\s*END OF (THE|THIS) PROJECT GUTENBERG', t, re.I)
    if m:
        t = t[:m.start()]
    t = re.sub(r'\[Illustration[^\]]*\]', '', t)
    t = re.sub(r'\[Footnote[^\]]*\]', '', t, flags=re.S)
    return t


def blocks_of(text):
    """Paragraph blocks with the number of blank lines before each."""
    out, cur, gap = [], [], 99
    blank = 0
    for raw in text.split('\n'):
        l = clean_line(raw)
        if not l.strip():
            if cur:
                out.append((gap, cur))
                cur = []
                blank = 0
            blank += 1
            continue
        if not cur:
            gap = blank
        cur.append(l)
    if cur:
        out.append((gap, cur))
    return out


SKIP_TITLES = re.compile(r'^(inhalt|inhaltsverzeichnis|contents|table des mati|indice|index|vorwort|vorrede des herausgebers|anmerkung|fußnote|fussnote|notes?|nachwort|einleitung des herausgebers|errata|druckfehler|transcriber|produced by|end of)', re.I)
NUMERAL = re.compile(r'^\s*([IVXLCDM]+|\d{1,4})\s*\.?\s*$')


def is_title_block(gap, lines, min_gap):
    if gap < min_gap or len(lines) > 2:
        return False
    for l in lines:
        s = l.strip()
        if len(s) > 72 or s.endswith((',', ';', ':', '-')):
            return False
    return True


def split_titled(text, author, work, src, lang, cat, kind, prose):
    bl = blocks_of(text)
    # decide the gap that marks titles: use 2 if common, else 3
    units, section, title, body = [], '', None, []

    def flush():
        if title is not None and body:
            units.append((section, title, body[:]))

    i = 0
    while i < len(bl):
        gap, lines = bl[i]
        if is_title_block(gap, lines, 2):
            nxt = bl[i + 1] if i + 1 < len(bl) else None
            if nxt and is_title_block(nxt[0], nxt[1], 1) and len(nxt[1]) <= 2 and (i + 2 < len(bl)) and NUMERAL.match(nxt[1][0]) and not NUMERAL.match(lines[0]):
                # section heading followed by a numbered poem
                flush()
                section = ' '.join(x.strip() for x in lines)
                title, body = None, []
                i += 1
                continue
            flush()
            title, body = ' '.join(x.strip() for x in lines), []
            i += 1
            continue
        if title is not None:
            if prose:
                body.append(' '.join(x.strip() for x in lines))
                body.append('')
            else:
                if body:
                    body.append('')
                body.extend(lines)
        i += 1
    flush()
    kept = 0
    for section, title, body in units:
        if SKIP_TITLES.match(title) or SKIP_TITLES.match(section or ''):
            continue
        verse = [l for l in body if l.strip()]
        if not verse:
            continue
        if not prose:
            avg = sum(len(l.strip()) for l in verse) / len(verse)
            if avg > 75 or len(verse) > 600 or len(verse) < 2:
                continue
            pages = sum(1 for l in verse if re.search(r'\s\d{1,3}\s*$', l))
            if pages > len(verse) * 0.3:
                continue
        t = title
        if NUMERAL.match(title) and section:
            t = f'{section} {title.strip().rstrip(".")}'
        if add(author, work, t, body, src, lang, cat, kind):
            kept += 1
    return kept


def split_aphorisms(text, author, work, src, lang, cat, kind):
    lines = [clean_line(l) for l in text.split('\n')]
    num_line = re.compile(r'^\s*(\d{1,4})\s*\.?\s*$')
    num_start = re.compile(r'^\s*(\d{1,4})\.\s+(\S.*)$')
    units, cur, n_cur, last, section, pending_head = [], [], None, 0, '', ''
    for idx, l in enumerate(lines):
        m = num_line.match(l) or num_start.match(l)
        if m:
            n = int(m.group(1))
            if n == last + 1 or (n == 1 and last > 5):
                if n_cur is not None:
                    units.append((section_for, n_cur, cur))
                if n == 1 and last > 5 and pending_head:
                    section = pending_head
                section_for = section
                n_cur, last, cur = n, n, []
                if num_start.match(l) and not num_line.match(l):
                    cur.append(num_start.match(l).group(2))
                pending_head = ''
                continue
        s = l.strip()
        if s and len(s) < 70 and not s.endswith(('.', ',', ';', ':')) and (idx + 1 < len(lines) and not lines[idx + 1].strip()):
            pending_head = s
        if n_cur is not None:
            cur.append(l)
    if n_cur is not None:
        units.append((section_for, n_cur, cur))
    kept = 0
    for section, n, body in units:
        paras, buf = [], []
        for l in body:
            if l.strip():
                buf.append(l.strip())
            elif buf:
                paras.append(' '.join(buf))
                paras.append('')
                buf = []
        if buf:
            paras.append(' '.join(buf))
        while paras and paras[-1] == '':
            paras.pop()
        if not paras or len(' '.join(paras)) > 12000:
            continue
        label = {'Maxime': 'Maxime', 'Pensée': 'Pensée'}.get(kind)
        t = f'{label} {n}' if label else (f'{work}, {section} {n}' if section and section.lower() not in work.lower() else f'{work} {n}')
        if add(author, work, t, paras, src, lang, cat, kind):
            kept += 1
    return kept


ROMAN = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100}


def split_dante(text, author, work, src, lang, cat, kind):
    lines = [clean_line(l) for l in text.split('\n')]
    cantica = ''
    pat = re.compile(r'^\s*(?:(inferno|purgatorio|paradiso)\s*[:•·,.\-–—]?\s*)?canto\s+([ivxlc]+|primo|\w+)\b.*$', re.I)
    head = re.compile(r'^\s*(?:la\s+)?(?:cantica\s+\w+\s*[:.-]?\s*)?(inferno|purgatorio|paradiso)\s*\.?\s*$', re.I)
    units, cur, title = [], [], None
    for l in lines:
        h = head.match(l)
        if h:
            cantica = h.group(1).capitalize()
            continue
        m = pat.match(l)
        if m and len(l.strip()) < 60:
            if m.group(1):
                cantica = m.group(1).capitalize()
            if title:
                units.append((title, cur))
            num = m.group(2).upper()
            title, cur = f'{cantica}, Canto {num}' if cantica else f'Canto {num}', []
            continue
        if title is not None:
            cur.append(l)
    if title:
        units.append((title, cur))
    kept = sum(1 for t, b in units if add(author, 'La Divina Commedia', t, b, src, lang, cat, kind))
    log(f'    dante cantos found: {len(units)}')
    return kept


CN = '〇一二三四五六七八九十百'


def split_daodejing(text, author, work, src, lang, cat, kind):
    lines = [clean_line(l) for l in text.split('\n')]
    pat = re.compile(r'^\s*第([一二三四五六七八九十百〇]+)章')
    units, cur, title = [], [], None
    for l in lines:
        m = pat.match(l)
        if m:
            if title:
                units.append((title, cur))
            title, cur = f'第{m.group(1)}章', []
            rest = l[m.end():].strip()
            if rest:
                cur.append(rest)
            continue
        if title is not None:
            cur.append(l)
    if title:
        units.append((title, cur))
    if not units:
        log('    daodejing: no 第…章 headings; first lines:', ' | '.join(l for l in lines[:30] if l.strip())[:600])
    return sum(1 for t, b in units if add(author, '道德經 (Daodejing)', t, b, src, lang, cat, kind))


def gitenberg_repo(gid=None, words=''):
    q = (f'{gid} in:name' if gid else words) + ' user:GITenberg'
    try:
        res = get('https://api.github.com/search/repositories?' + urllib.parse.urlencode({'q': q, 'per_page': 30}), as_json=True, auth=True, tries=2, timeout=40)
    except Exception as e:  # noqa: BLE001
        log(f'    gitenberg search failed: {e}')
        return None
    finally:
        time.sleep(2.2)
    items = res.get('items', [])
    if gid:
        items = [r for r in items if r['name'].endswith('_' + str(gid))]
        return items[0] if items else None
    ws = [fold(w) for w in words.split() if len(w) > 2]
    best = None
    for r in items:
        name = fold(r['name'].replace('-', ' '))
        sc = sum(1 for w in ws if w in name)
        if sc and (best is None or sc > best[0]):
            best = (sc, r)
    return best[1] if best and best[0] >= max(1, len(ws) - 1) else None


def gitenberg_text(repo):
    try:
        files = get(f"https://api.github.com/repos/{repo['full_name']}/contents", as_json=True, auth=True, tries=2, timeout=40)
    except Exception as e:  # noqa: BLE001
        log(f'    gitenberg contents failed: {e}')
        return None
    txt = [f for f in files if f['name'].endswith('.txt') and f['type'] == 'file']
    if not txt:
        return None
    txt.sort(key=lambda f: (0 if f['name'].endswith('-0.txt') else 1 if f['name'].endswith('-8.txt') else 2, -f['size']))
    f = txt[0]
    raw = get(f"https://raw.githubusercontent.com/{repo['full_name']}/{repo.get('default_branch', 'master')}/{urllib.parse.quote(f['name'])}", timeout=90)
    if f['name'].endswith('-8.txt'):
        raw = raw.decode('latin-1').encode('utf-8')
    return raw


def mirror_text(gid):
    d = '/'.join(str(gid)[:-1]) if gid >= 10 else '0'
    for base in ['https://gutenberg.pglaf.org', 'https://aleph.gutenberg.org', 'https://mirror.csclub.uwaterloo.ca/gutenberg']:
        for name, enc in [(f'{gid}-0.txt', 'utf-8'), (f'{gid}-8.txt', 'latin-1'), (f'{gid}.txt', 'utf-8')]:
            try:
                raw = get(f'{base}/{d}/{gid}/{name}', tries=1, timeout=30)
                return raw if enc == 'utf-8' else raw.decode('latin-1').encode('utf-8')
            except Exception:  # noqa: BLE001
                continue
    try:
        return get(f'https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt', tries=1, timeout=30)
    except Exception:  # noqa: BLE001
        return None


def gutenberg():
    for author, search, lang, parser, cat, kind, gid in GUTENBERG:
        t0 = time.time()
        repo = gitenberg_repo(gid=gid) if gid else gitenberg_repo(words=search)
        raw, title = None, ''
        if repo:
            gid = gid or int(re.search(r'_(\d+)$', repo['name']).group(1))
            title = re.sub(r'_\d+$', '', repo['name']).replace('-', ' ')
            try:
                raw = gitenberg_text(repo)
            except Exception as e:  # noqa: BLE001
                log(f'    gitenberg download failed: {e}')
        if raw is None and gid:
            raw = mirror_text(gid)
        if raw is None and not gid:
            found = gutendex(search, lang)
            if found and found[0]:
                gid, title = found[1]['id'], found[1].get('title', '')
                raw = mirror_text(gid)
        if raw is None:
            log(f'  - {author} / {search}: no text found ({time.time() - t0:.0f}s)')
            continue
        text = strip_gutenberg(raw)
        m = re.search(r'^Title:\s*(.+)$', raw.decode('utf-8', 'replace'), re.M)
        if m:
            title = m.group(1).strip()
        work = re.sub(r'\s*\(.*?\)', '', re.split(r'[:;]', title)[0]).strip() or search
        src = f'Project Gutenberg #{gid}'
        if parser == 'poems':
            k = split_titled(text, author, work, src, lang, cat, kind, prose=False)
        elif parser == 'titled_prose':
            k = split_titled(text, author, work, src, lang, cat, kind, prose=True)
        elif parser == 'aphorisms':
            k = split_aphorisms(text, author, work, src, lang, cat, kind)
        elif parser == 'dante':
            k = split_dante(text, author, work, src, lang, cat, kind)
        elif parser == 'daodejing':
            k = split_daodejing(text, author, work, src, lang, cat, kind)
        else:
            k = 0
        items = [x for x in ITEMS.get(author, []) if x['src'] == src]
        sample = ' || '.join(f"{x['t'][:40]}: {next((l for l in x['x'] if l.strip()), '')[:50]}" for x in (items[:2] + items[len(items) // 2:len(items) // 2 + 1]))
        log(f'  + {author} / "{title[:60]}" (#{gid}): {k} ({time.time() - t0:.0f}s)  e.g. {sample}')


# ---------------------------------------------------------------- Perseus (TEI)
NS = '{http://www.tei-c.org/ns/1.0}'
SKIP_TAGS = {'note', 'bibl', 'head', 'ref', 'del', 'gap', 'figure', 'label'}
PERSEUS = [
    # author, repo, path glob, work label, depth, title pattern, lang, cat, kind
    ('Marcus Aurelius', 'canonical-greekLit', 'data/tlg0562/tlg001', 'Τὰ εἰς ἑαυτόν (Meditations)', 2, '{0}.{1}', 'grc', 'Philosophy', 'Ὑπόμνημα'),
    ('Epictetus', 'canonical-greekLit', 'data/tlg0557/tlg002', 'Ἐγχειρίδιον (Enchiridion)', 1, '{0}', 'grc', 'Philosophy', 'Chapter'),
    ('Plato', 'canonical-greekLit', 'data/tlg0059/tlg002', 'Ἀπολογία Σωκράτους (Apology)', 1, '{0}', 'grc', 'Philosophy', 'Section'),
    ('Plato', 'canonical-greekLit', 'data/tlg0059/tlg011', 'Συμπόσιον (Symposium)', 1, '{0}', 'grc', 'Love', 'Section'),
    ('Catullus', 'canonical-latinLit', 'data/phi0472/phi001', 'Carmina', 1, 'Carmen {0}', 'la', 'Love', 'Carmen'),
    ('Horace', 'canonical-latinLit', 'data/phi0893/phi001', 'Carmina (Odes)', 2, '{0}.{1}', 'la', 'Philosophy', 'Ode'),
    ('Virgil', 'canonical-latinLit', 'data/phi0690/phi001', 'Eclogae', 1, 'Ecloga {0}', 'la', 'Nature', 'Ecloga'),
    ('Seneca', 'canonical-latinLit', 'data/phi1017/phi015', 'Epistulae morales ad Lucilium', 1, 'Epistula {0}', 'la', 'Philosophy', 'Epistula'),
]


def itertext(e):
    if e.text:
        yield e.text
    for c in e:
        tag = c.tag.replace(NS, '') if isinstance(c.tag, str) else ''
        if tag not in SKIP_TAGS:
            yield from itertext(c)
        if c.tail:
            yield c.tail


def norm_ws(s):
    return re.sub(r'\s+', ' ', s).strip()


def textparts(div):
    return [c for c in div if isinstance(c.tag, str) and c.tag == NS + 'div' and c.get('type') == 'textpart']


def units_at(div, depth, path):
    if depth == 0:
        return [(path, div)]
    out = []
    for c in textparts(div):
        out += units_at(c, depth - 1, path + [c.get('n') or '?'])
    return out


def unit_lines(u):
    ls = [l for l in u.iter(NS + 'l')]
    if ls:
        return [norm_ws(''.join(itertext(l))) for l in ls]
    ps = [p for p in u.iter(NS + 'p')]
    if ps:
        out = []
        for p in ps:
            t = norm_ws(''.join(itertext(p)))
            if t:
                out += [t, '']
        return out
    t = norm_ws(''.join(itertext(u)))
    return [t] if t else []


def perseus():
    repos = {}
    for author, repo, path, work, depth, pat, lang, cat, kind in PERSEUS:
        repos.setdefault(repo, set()).add(path)
    base = '/tmp/perseus'
    os.makedirs(base, exist_ok=True)
    for repo, paths in repos.items():
        d = os.path.join(base, repo)
        try:
            if not os.path.isdir(d):
                subprocess.run(['git', 'clone', '--depth', '1', '--filter=blob:none', '--sparse', f'https://github.com/PerseusDL/{repo}.git', d], check=True, capture_output=True)
            subprocess.run(['git', '-C', d, 'sparse-checkout', 'set'] + sorted(paths), check=True, capture_output=True)
        except Exception as e:  # noqa: BLE001
            log(f'  ! Perseus {repo}: {e}')
    for author, repo, path, work, depth, pat, lang, cat, kind in PERSEUS:
        d = os.path.join(base, repo, path)
        if not os.path.isdir(d):
            log(f'  - {author} / {work}: path missing')
            continue
        files = sorted(f for f in os.listdir(d) if f.endswith('.xml') and ('grc' in f or 'lat' in f))
        if not files:
            log(f'  - {author} / {work}: no edition file in {os.listdir(d)}')
            continue
        f = files[0]
        try:
            root = ET.parse(os.path.join(d, f)).getroot()
        except Exception as e:  # noqa: BLE001
            log(f'  ! {author} / {f}: {e}')
            continue
        edition = next((x for x in root.iter(NS + 'div') if x.get('type') == 'edition'), None)
        if edition is None:
            log(f'  - {author} / {f}: no edition div')
            continue
        # describe the structure for the log
        sub, lvl, cur = [], 0, edition
        while textparts(cur) and lvl < 4:
            tp = textparts(cur)
            sub.append(f"{tp[0].get('subtype')}×{len(tp)}")
            cur, lvl = tp[0], lvl + 1
        ed_title = norm_ws(''.join(itertext(root.find(f'.//{NS}titleStmt/{NS}title')))) if root.find(f'.//{NS}titleStmt/{NS}title') is not None else work
        src = f'Perseus Digital Library, {f.replace(".xml", "")} (CC BY-SA 4.0)'
        kept = 0
        for p, u in units_at(edition, min(depth, lvl), []):
            lines = unit_lines(u)
            t = pat.format(*(p + ['', '']))
            if lang == 'la' and author == 'Horace' and len(p) >= 2:
                roman = ['I', 'II', 'III', 'IV', 'V']
                try:
                    t = f'{roman[int(p[0]) - 1]}.{p[1]}'
                except (ValueError, IndexError):
                    pass
            if author == 'Epictetus':
                t = f'Ἐγχειρίδιον {p[0]}'
            if add(author, work, t, lines, src, lang, cat, kind):
                kept += 1
        log(f'  + {author} / {work} ({f}; structure {" > ".join(sub)}): {kept}')


# ---------------------------------------------------------------- write
def main():
    os.makedirs(OUT, exist_ok=True)
    log('== Perseus')
    perseus()
    log('== PoetryDB')
    poetrydb()
    log('== Project Gutenberg')
    gutenberg()
    shards, total = [], 0
    for f in os.listdir(OUT):
        if f.endswith('.json') and f != 'index.json':
            os.remove(os.path.join(OUT, f))
    for author in sorted(ITEMS, key=lambda a: fold(a.split()[-1])):
        items = ITEMS[author]
        s = slug(author)
        data = json.dumps(items, ensure_ascii=False, separators=(',', ':'))
        with open(os.path.join(OUT, s + '.json'), 'w', encoding='utf-8') as fh:
            fh.write(data)
        h = hashlib.sha1(data.encode()).hexdigest()[:12]
        cats = {}
        for it in items:
            for c in it['c']:
                cats[c] = cats.get(c, 0) + 1
        shards.append({'author': author, 'file': s + '.json', 'count': len(items), 'famous': sum(1 for it in items if it.get('f')),
                       'hash': h, 'bytes': len(data.encode()), 'cats': cats, 'langs': sorted({it['l'] for it in items})})
        total += len(items)
    version = hashlib.sha1(''.join(x['hash'] for x in shards).encode()).hexdigest()[:12]
    idx = {'version': version, 'built': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'total': total, 'shards': shards}
    with open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8') as fh:
        json.dump(idx, fh, ensure_ascii=False, indent=1)
    log(f'== {total} passages by {len(shards)} authors, version {version}')
    for x in shards:
        log(f'   {x["count"]:5d}  ({x["famous"]:3d} famous)  {x["author"]}  {x["cats"]}')
    with open(os.path.join(OUT, 'build-log.txt'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(LOG) + '\n')


if __name__ == '__main__':
    main()
