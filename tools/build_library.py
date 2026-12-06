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
from tidy import tidy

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
    'da': {'Love': ['kjærlig', 'elsk', 'hjert', 'kys'], 'Nature': ['hav', 'himmel', 'træ', 'blomst', 'sol', 'maane', 'stjern', 'skov']},
    'en': {'Love': ['love', 'lov', 'belov', 'kiss', 'lips', 'lover', 'darling', 'desire', 'passion', 'bride', 'sweetheart', 'embrace', 'adore', 'heart', 'wooe', 'woo'],
           'Nature': ['sea', 'sky', 'skies', 'tree', 'flower', 'rose', 'sun', 'moon', 'star', 'river', 'wind', 'spring', 'summer', 'autumn', 'winter', 'bird', 'field', 'mountain', 'hill', 'wood', 'forest', 'leaf', 'leaves', 'cloud', 'dawn', 'meadow', 'grass', 'snow', 'wave', 'ocean', 'garden', 'lark', 'nightingale', 'brook', 'stream', 'blossom', 'daffodil', 'thrush']},
    'de': {'Love': ['lieb', 'kuss', 'küss', 'kuß', 'geliebt', 'herz', 'braut', 'busen', 'umarm', 'zärtlich', 'mädchen', 'liebchen'],
           'Nature': ['meer', 'himmel', 'baum', 'bäum', 'blume', 'blüt', 'blüth', 'sonne', 'mond', 'stern', 'fluss', 'fluß', 'strom', 'wald', 'wäld', 'berg', 'wiese', 'wolk', 'frühling', 'winter', 'sommer', 'vogel', 'vögel', 'nachtigall', 'garten', 'quell', 'bach', 'rose', 'wind', 'regen', 'schnee', 'welle', 'feld', 'flur', 'thal', 'tal', 'gipfel', 'laub', 'blatt']},
    'fr': {'Love': ['amour', 'aim', 'amant', 'baiser', 'cœur', 'coeur', 'bien-aim', 'maîtresse', 'tendresse', 'caress'],
           'Nature': ['mer', 'ciel', 'cieux', 'fleur', 'soleil', 'lune', 'étoile', 'arbre', 'forêt', 'bois', 'vent', 'pluie', 'printemps', 'automne', 'hiver', 'été', 'oiseau', 'rivière', 'fleuve', 'vague', 'nuage', 'rose', 'prairie', 'jardin']},
    'it': {'Love': ['amor', 'amare', 'amat', 'cuor', 'bacio', 'baci', 'donna', 'bella', 'desio'],
           'Nature': ['mare', 'cielo', 'ciel', 'fiore', 'fior', 'sole', 'luna', 'stella', 'stelle', 'selva', 'bosco', 'monte', 'onda', 'vento', 'nube', 'prato', 'campagna', 'primavera', 'autunno', 'inverno', 'augell', 'fiume', 'rosa']},
    'la': {'Love': ['amor', 'amo', 'amat', 'amant', 'basia', 'basi', 'puella', 'cor', 'desider'],
           'Nature': ['mare', 'maris', 'caelum', 'caeli', 'sol', 'luna', 'stella', 'silva', 'flumen', 'unda', 'mons', 'monte', 'ventus', 'vent', 'nubes', 'flos', 'flor', 'arbor', 'ver', 'aestas', 'autumn', 'hiems', 'pratum', 'avis', 'rus', 'rura']},
}


def categorise(text, default, lang='en', strict=False):
    stems = STEMS.get(lang)
    if not stems:
        return [default]
    words = re.findall(r"[^\W\d_]+", text.lower())
    n = max(len(words), 1)
    scores = {}
    for cat, sts in stems.items():
        hits = 0
        for w in words:
            for st in sts:
                if (w == st) if len(st) <= 3 else w.startswith(st):
                    hits += 1
                    break
        scores[cat] = (hits, hits * 100.0 / n)
    need_h, need_d = (5, 3.5) if strict else (2, 1.6)
    picked = [c for c, (h, d) in sorted(scores.items(), key=lambda kv: -kv[1][1]) if h >= need_h and d >= need_d]
    if strict and default not in picked:
        picked = [default] + picked
    return picked or [default]


# ---------------------------------------------------------------- famous lists (titles or first lines, matched loosely)
FAMOUS = {
    'William Shakespeare': ['sonnet 18', 'sonnet 29', 'sonnet 30', 'sonnet 55', 'sonnet 60', 'sonnet 73', 'sonnet 94', 'sonnet 106', 'sonnet 116', 'sonnet 129', 'sonnet 130', 'sonnet 138', 'sonnet 144', 'sonnet 147',
                            'shall i compare thee', 'when, in disgrace', "that time of year", 'let me not to the marriage', 'my mistress\' eyes'],
    'William Blake': ['the tyger', 'the tiger', 'the sick rose', 'a poison tree', 'the chimney sweeper', 'holy thursday', 'the divine image', 'infant joy', 'the garden of love', 'auguries of innocence', 'the clod and the pebble', 'ah! sun-flower', ],
    'William Wordsworth': ['i wandered lonely', 'daffodils', 'tintern abbey', 'westminster bridge', 'the world is too much with us', 'intimations of immortality', 'she dwelt among', 'a slumber did my spirit', 'lines written in early spring', 'the solitary reaper', 'surprised by joy', 'london, 1802', 'my heart leaps up', 'the tables turned', 'it is a beauteous evening'],
    'John Keats': ['ode to a nightingale', 'ode on a grecian urn', 'to autumn', 'ode on melancholy', 'bright star', 'la belle dame', 'chapman', 'when i have fears', 'ode to psyche', 'endymion', 'the eve of st. agnes', 'ode on indolence'],
    'Percy Bysshe Shelley': ['ozymandias', 'ode to the west wind', 'to a skylark', "love's philosophy", 'mont blanc', 'music, when soft voices', 'one word is too often', 'hymn to intellectual beauty', 'adonais', 'england in 1819', 'the indian serenade', ],
    'Lord Byron': ['she walks in beauty', "so we'll go no more", 'when we two parted', 'sennacherib', 'there be none of beauty', 'on this day i complete', 'stanzas for music', 'the prisoner of chillon'],
    'Emily Dickinson': ['because i could not stop', 'hope is the thing', 'i heard a fly buzz', "there's a certain slant", "i'm nobody", 'success is counted sweetest', 'the soul selects', 'wild nights', 'a bird came down', 'i felt a funeral', 'tell all the truth', 'my life closed twice', 'the brain is wider', 'after great pain', 'i taste a liquor', 'this is my letter to the world', 'a narrow fellow', 'i never saw a moor', 'if i can stop one heart', "i'm nobody! who are you", 'much madness is divinest sense', 'i dwell in possibility'],
    'Alfred Lord Tennyson': ['in memoriam xxvii', 'ring out, wild bells', 'in memoriam cvi', 'in memoriam liv', 'in memoriam vii', 'ulysses', 'crossing the bar', 'the lady of shalott', 'break, break, break', 'tears, idle tears', 'the charge of the light brigade', 'tithonus', 'the kraken', 'now sleeps the crimson petal', 'the lotos-eaters', 'come into the garden'],
    'Walt Whitman': ['o captain', 'when lilacs last', 'song of myself', 'i hear america singing', 'a noiseless patient spider', "learn'd astronomer", 'crossing brooklyn ferry', 'out of the cradle', 'i sing the body electric', 'o me! o life', 'beat! beat! drums', 'the voice of the rain'],
    'John Donne': ['death, be not proud', 'death be not proud', 'the sun rising', 'the sunne rising', 'the flea', 'forbidding mourning', 'the good-morrow', 'the canonization', 'batter my heart', 'the ecstasy', 'air and angels', 'go and catch a falling star', 'the relic', 'a hymn to god the father', 'the anniversary'],
    'Elizabeth Barrett Browning': ['how do i love thee', 'sonnets from the portuguese', 'a musical instrument', 'the cry of the children'],
    'Robert Browning': ['my last duchess', 'meeting at night', 'parting at morning', 'home-thoughts', 'porphyria', 'the lost leader', 'a grammarian', 'andrea del sarto', 'love among the ruins', 'two in the campagna', 'rabbi ben ezra', 'childe roland'],
    'Gerard Manley Hopkins': ['pied beauty', 'the windhover', "god's grandeur", 'spring and fall', 'as kingfishers catch fire', 'binsey poplars', 'carrion comfort', 'the starlight night', 'inversnaid', 'heaven-haven', 'felix randal', 'no worst, there is none'],
    'W. B. Yeats': ['innisfree', 'when you are old', 'the second coming', 'sailing to byzantium', 'easter, 1916', 'the wild swans at coole', 'leda and the swan', 'cloths of heaven', 'the stolen child', 'salley gardens', 'an irish airman', 'the song of wandering aengus', 'among school children', 'no second troy', 'the fiddler of dooney'],
    'John Milton': ['on his blindness', 'when i consider how my light', 'paradise lost', 'lycidas', "l'allegro", 'il penseroso', 'on his deceased wife', 'methought i saw', 'on the late massacre', 'how soon hath time'],
    'Samuel Taylor Coleridge': ['kubla khan', 'the rime of the ancient mariner', 'frost at midnight', 'this lime-tree bower', 'dejection: an ode', 'christabel', 'the eolian harp', 'work without hope'],
    'Robert Burns': ['a red, red rose', 'to a mouse', 'auld lang syne', 'to a louse', 'john anderson', 'ae fond kiss', 'a man\'s a man', 'tam o\' shanter', 'highland mary', 'my heart\'s in the highlands'],
    'Edgar Allan Poe': ['the raven', 'annabel lee', 'a dream within a dream', 'to helen', 'the bells', 'eldorado', 'lenore', 'ulalume', 'the city in the sea', 'sonnet—to science', 'sonnet to science'],
    'Christina Rossetti': ['mid-winter', 'goblin market', 'up-hill', 'a birthday', 'who has seen the wind', 'in an artist\'s studio', 'a better resurrection', 'when i am dead'],
    'Andrew Marvell': ['to his coy mistress', 'the definition of love', 'bermudas', 'an horatian ode'],
    'George Herbert': ['love (iii)', 'love bade me welcome', 'the collar', 'easter wings', 'the pulley', ],
    'Emily Bronte': ['no coward soul', 'remembrance', 'the old stoic', 'love and friendship', 'often rebuked', 'spellbound', 'the night is darkening'],
    'Matthew Arnold': ['dover beach', 'the forsaken merman', 'the scholar-gipsy', 'to marguerite', 'thyrsis'],
    'Thomas Hardy': ['the darkling thrush', 'neutral tones', 'the convergence of the twain', 'channel firing', 'in time of', 'the oxen', 'afterwards', 'during wind and rain'],
    'A. E. Housman': ['loveliest of trees', 'when i was one-and-twenty', 'to an athlete dying young', 'is my team ploughing', 'into my heart an air', 'with rue my heart is laden', 'terence, this is stupid stuff', 'on wenlock edge'],
    'Rudyard Kipling': ['if—', 'if-', 'recessional', 'gunga din', 'mandalay', 'the white man', 'the gods of the copybook', 'a smuggler\'s song'],
    'Wilfred Owen': ['dulce et decorum', 'anthem for doomed youth', 'futility', 'strange meeting', 'exposure', 'insensibility', 'the send-off', 'disabled'],
    'Henry Wadsworth Longfellow': ['a psalm of life', 'paul revere', 'the arrow and the song', 'the tide rises', 'the village blacksmith', 'snow-flakes', 'the children\'s hour', 'evangeline', 'the song of hiawatha', 'my lost youth'],
    'Ralph Waldo Emerson': ['concord hymn', 'the rhodora', 'the snow-storm', 'give all to love', 'the humble-bee'],
    'Oscar Wilde': ['the ballad of reading gaol', 'impression du matin', 'helas', 'symphony in yellow', 'the harlot\'s house'],
    'Robert Herrick': ['to the virgins', 'gather ye rosebuds', 'upon julia\'s clothes', 'delight in disorder', 'to daffodils', 'corinna\'s going a-maying', 'the argument of his book'],
    'Thomas Gray': ['elegy written in a country', 'ode on a distant prospect', 'ode on the death of a favourite cat', 'sonnet on the death of richard west'],
    'John Clare': ['i am', 'first love', 'the badger', 'the nightingale\'s nest', 'clock-a-clay', 'the mores'],
    'Edmund Spenser': ['amoretti', 'one day i wrote her name', 'prothalamion', 'epithalamion'],
    'Philip Sidney': ['astrophel', 'loving in truth', 'with how sad steps', 'leave me, o love', 'my true love hath my heart'],
    'Ben Jonson': ['song: to celia', 'drink to me only', 'on my first son', 'still to be neat', 'it is not growing like a tree', 'to the memory of my beloved'],
    'Sara Teasdale': ['there will come soft rains', 'i shall not care', 'august moonrise'],
    'Rupert Brooke': ['the soldier', 'the old vicarage', 'the great lover', ],
    'Edward Thomas': ['adlestrop', 'tall nettles', 'lights out', 'as the team\'s head-brass'],
    'Henry Vaughan': ['the retreat', 'they are all gone', 'the night'],
    'William Cowper': ['the poplar field', 'the castaway', 'light shining out of darkness', 'god moves in a mysterious way', 'the solitude of alexander selkirk'],
    'Alexander Pope': ['an essay on man', 'an essay on criticism', 'ode on solitude', 'the rape of the lock', 'epistle to dr arbuthnot'],
    'Robert Louis Stevenson': ['requiem', 'my shadow', 'the land of counterpane', 'from a railway carriage', 'the vagabond', 'windy nights'],
    'Paul Laurence Dunbar': ['we wear the mask', 'i know why the caged bird', 'a negro love song'],
    'Amy Lowell': ['september, 1918', 'a decade', 'madonna of the evening flowers', ],
    'Stephen Crane': ['in the desert', 'a man said to the universe', 'war is kind', 'i saw a man pursuing the horizon', 'black riders'],
    'Lewis Carroll': ['jabberwocky', 'the walrus and the carpenter', 'you are old, father william', 'the hunting of the snark', 'how doth the little crocodile'],
    'Edward Lear': ['the owl and the pussy-cat', 'the jumblies', 'the dong with a luminous nose', 'the pobble who has no toes'],
    'Walter Scott': ['lochinvar', 'breathes there the man', 'proud maisie', 'the lady of the lake', 'marmion'],
    'Johann Wolfgang von Goethe': ['erlkönig', 'erlkonig', 'ganymed', 'heidenröslein', 'heidenroslein', 'mailied', 'willkommen und abschied', 'gefunden', 'wandrers nachtlied', 'ein gleiches', 'an den mond', 'selige sehnsucht', 'der zauberlehrling', 'grenzen der menschheit', 'das göttliche', 'das gottliche', 'gingo biloba', 'ginkgo biloba', 'nähe des geliebten', 'nahe des geliebten', 'der fischer', 'der könig in thule', 'der konig in thule'],
    'Heinrich Heine': ['ich weiß nicht, was soll es bedeuten', 'ich weiss nicht, was soll es bedeuten', 'ein fichtenbaum', 'du bist wie eine blume', 'im wunderschönen monat mai', 'im wunderschonen monat mai', 'auf flügeln des gesanges', 'auf flugeln des gesanges', 'die grenadiere', 'ein jüngling liebt ein mädchen', 'ein jungling liebt ein madchen', 'aus meinen tränen sprießen', 'die rose, die lilie', 'das meer erglänzte', 'leise zieht durch mein gemüt', 'nachtgedanken', 'die lorelei'],
    'Rainer Maria Rilke': ['der panther', 'herbsttag', 'archaïscher torso', 'archaischer torso', 'das karussell', 'ich lebe mein leben in wachsenden ringen', 'liebes-lied', 'der schwan', 'römische fontäne', 'romische fontane', 'die flamingos', 'der ball', 'blaue hortensie', 'erste elegie', 'wer, wenn ich schriee'],
    'Friedrich Hölderlin': ['hälfte des lebens', 'halfte des lebens', 'an die parzen', 'hyperions schicksalslied', 'brod und wein', 'brot und wein', 'patmos', 'der neckar', 'abendphantasie', 'andenken', 'da ich ein knabe war', 'die eichbäume', 'lebenslauf', 'sokrates und alcibiades', 'menons klagen um diotima'],
    'Joseph von Eichendorff': ['mondnacht', 'der frohe wandersmann', 'wem gott will rechte gunst', 'wünschelrute', 'wunschelrute', 'schläft ein lied', 'zwielicht', 'in einem kühlen grunde', 'das zerbrochene ringlein', 'lockung', 'im abendrot'],
    'Friedrich Schiller': ['an die freude', 'die bürgschaft', 'die burgschaft', 'das lied von der glocke', 'der handschuh', 'nänie', 'nanie', 'der taucher', 'die götter griechenlandes', 'die worte des glaubens', 'das ideal und das leben', 'der ring des polykrates', 'die kraniche des ibykus'],
    'Eduard Mörike': ["er ist's", 'er ists', 'septembermorgen', 'um mitternacht', 'auf eine lampe', 'verborgenheit', 'das verlassene mägdlein', 'in der frühe', 'denk es, o seele', 'im frühling'],
    'Novalis': ['hymnen an die nacht', 'wenn nicht mehr zahlen und figuren'],
    'Georg Trakl': ['grodek', 'verklärter herbst', 'verklarter herbst', 'ein winterabend', 'der herbst des einsamen', 'im winter', 'de profundis', 'helian', 'sebastian im traum', 'abendlied'],
    'Charles Baudelaire': ["l'albatros", 'correspondances', 'harmonie du soir', "l'invitation au voyage", 'recueillement', 'à une passante', 'a une passante', 'élévation', 'elevation', 'hymne à la beauté', 'le chat', 'une charogne', 'au lecteur', 'enivrez-vous', "l'homme et la mer", 'les phares', 'la vie antérieure'],
    'Giacomo Leopardi': ["l'infinito", 'a silvia', 'alla luna', 'il sabato del villaggio', 'la ginestra', 'canto notturno', 'la sera del dì di festa', 'a se stesso', 'le ricordanze', 'il passero solitario', 'la quiete dopo la tempesta'],
    'Francesco Petrarca': ['solo et pensoso', 'solo e pensoso', "erano i capei d'oro", 'chiare, fresche et dolci acque', 'chiare, fresche e dolci', 'benedetto sia', "voi ch'ascoltate", 'pace non trovo', "la vita fugge"],
    'Dante Alighieri': ['inferno, canto i', 'inferno, canto iii', 'inferno, canto v', 'inferno, canto xxvi', 'inferno, canto xxxiii', 'inferno, canto xxxiv', 'purgatorio, canto i', 'purgatorio, canto xxx', 'paradiso, canto i', 'paradiso, canto xxxiii'],
    'Friedrich Nietzsche': ['von den drei verwandlungen', 'der tolle mensch', 'das grösste schwergewicht', 'das grosste schwergewicht', 'amor fati', 'wer mit ungeheuern kämpft', 'wer mit ungeheuern kampft', 'was mich nicht umbringt', 'gott ist todt', 'gott ist tot', 'ohne musik wäre das leben', 'ohne musik ware das leben', 'fröhliche wissenschaft 125', 'fröhliche wissenschaft 341', 'fröhliche wissenschaft 276', 'fröhliche wissenschaft 290', 'fröhliche wissenschaft 108', 'jenseits von gut und böse 146', 'jenseits von gut und böse 68', 'von den drei verwandlungen', 'vom lesen und schreiben', 'zarathustra\'s vorrede', 'das trunkne lied', 'vom wege des schaffenden', 'von der schenkenden tugend', 'götzen-dämmerung, sprüche und pfeile 8'],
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
    'Ludwig Wittgenstein': ['1', '1.1', '2.1', '4.0031', '4.112', '5.6', '5.62', '6.4311', '6.44', '6.45', '6.52', '6.521', '6.54', '7'],
    'Alfred North Whitehead': ['civilisation advances by extending', 'civilization advances by extending', 'the utmost abstractions are the true weapons', 'fallacy of misplaced concreteness'],
    'Henri Bergson': ['exister consiste à changer', 'la durée', 'élan vital', 'le rire'],
    'Albert Einstein': ['raum und zeit', 'gleichzeitigkeit', 'relativitätsprinzip'],
}


def is_famous(author, title, first, work=''):
    keys = FAMOUS.get(author, [])
    hay = fold(title + ' | ' + first[:400])
    for k in keys:
        if re.search(r'(?<![\w])' + re.escape(fold(k)) + r'(?![\w])', hay):
            return True
    return False


PROSE_KINDS = {'Aphorismus', 'Maxime', 'Pensée', 'Rede', 'Epistula', 'Ὑπόμνημα', 'Chapter', 'Section', 'Kapitel', 'Hymne'}
ITEMS = {}  # author -> list
SEEN = {}   # author -> normalised first lines already kept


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
    strict = kind in PROSE_KINDS
    it = {'i': iid, 'a': author, 'w': work, 't': title, 'src': source, 'l': lang,
          'c': categorise(text, default_cat, lang, strict), 'k': kind, 'x': lines}
    if is_famous(author, title, first, work):
        it['f'] = 1
    ITEMS.setdefault(author, [])
    fl = re.sub(r'\W+', '', fold(first))[:48] + f'|{min(len(lines), 400) // 8}'
    seen = SEEN.setdefault(author, set())
    if fl in seen or any(x['i'] == iid for x in ITEMS[author][-50:]):
        DROPPED.append(f'{author} | {work} | {title[:50]} | duplicate of an earlier source | {first.strip()[:60]}')
        return False
    seen.add(fl)
    ITEMS[author].append(it)
    return True


def clean_line(l):
    l = l.replace('﻿', '').replace('\r', '')
    l = re.sub(r'\[(\d+|[a-z])\]', '', l)           # footnote markers
    l = re.sub(r'(?<!\w)_(\S(?:.*?\S)?)_(?!\w)', r'\1', l)  # _italics_ markup
    l = re.sub(r'(?<!-)--(?!-)', '—', l)                    # Gutenberg's -- is a dash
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
# author, title words (without the author's name), language, parser, default category, kind, Gutenberg id or None,
# options: n = how many matching books to take, num = 'poems' when numerals mark separate poems, work = display title
G = [
    ('Dante Alighieri', 'divina commedia', 'it', 'dante', 'Philosophy', 'Canto', 1012, {'work': 'La Divina Commedia'}),
    ('Friedrich Nietzsche', 'zarathustra', 'de', 'titled_prose', 'Philosophy', 'Rede', 7205, {'work': 'Also sprach Zarathustra'}),
    ('Friedrich Nietzsche', 'jenseits', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', 7204, {'work': 'Jenseits von Gut und Böse'}),
    ('Friedrich Nietzsche', 'götzen', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', 7203, {'work': 'Götzen-Dämmerung'}),
    ('Friedrich Nietzsche', 'menschliches', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', 7207, {'work': 'Menschliches, Allzumenschliches'}),
    ('Friedrich Nietzsche', 'fröhliche wissenschaft', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', None, {'work': 'Die fröhliche Wissenschaft'}),
    ('Friedrich Nietzsche', 'morgenröthe', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', None, {'work': 'Morgenröthe'}),
    ('François de La Rochefoucauld', 'maximes', 'fr', 'aphorisms', 'Philosophy', 'Maxime', 14913, {'work': 'Réflexions ou sentences et maximes morales'}),
    ('Blaise Pascal', 'pensées', 'fr', 'aphorisms', 'Philosophy', 'Pensée', None, {'work': 'Pensées'}),
    ('Alfred North Whitehead', '', 'en', 'paragraphs', 'Philosophy', 'Passage', None, {'n': 8}),
    ('Henri Bergson', '', 'fr', 'paragraphs', 'Philosophy', 'Passage', None, {'n': 8}),
    ('Henri Bergson', '', 'en', 'paragraphs', 'Philosophy', 'Passage', None, {'n': 6, 'fallback': True}),
    ('Albert Einstein', '', 'de', 'paragraphs', 'Nature', 'Abschnitt', None, {'n': 4}),
    ('Albert Einstein', 'relativity', 'en', 'paragraphs', 'Nature', 'Passage', None, {'n': 2, 'fallback': True}),
    ('Albert Einstein', 'sidelights', 'en', 'paragraphs', 'Nature', 'Passage', None, {'n': 1, 'fallback': True}),
    ('Johann Wolfgang von Goethe', 'maximen', 'de', 'aphorisms', 'Philosophy', 'Maxime', None, {'work': 'Maximen und Reflexionen'}),
    ('Georg Christoph Lichtenberg', 'aphorismen', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', None, {'work': 'Aphorismen'}),
    ('Marie von Ebner-Eschenbach', 'aphorismen', 'de', 'aphorisms', 'Philosophy', 'Aphorismus', None, {'work': 'Aphorismen'}),
    ('Joseph Joubert', 'pensées', 'fr', 'aphorisms', 'Philosophy', 'Pensée', None, {}),
    ('Michel de Montaigne', 'essais', 'fr', 'titled_prose', 'Philosophy', 'Essai', None, {'n': 1}),
    ('Søren Kierkegaard', 'enten-eller', 'da', 'titled_prose', 'Philosophy', 'Kapitel', None, {}),
    ('Laozi', '道德經', 'zh', 'daodejing', 'Philosophy', 'Kapitel', 7337, {'work': '道德經 (Daodejing)'}),
    ('Heinrich Heine', 'buch der lieder', 'de', 'poems', 'Love', 'Gedicht', 3498, {'num': 'poems', 'work': 'Buch der Lieder'}),
    ('Heinrich Heine', 'neue gedichte', 'de', 'poems', 'Love', 'Gedicht', None, {'num': 'poems'}),
    ('Heinrich Heine', 'romanzero', 'de', 'poems', 'Philosophy', 'Gedicht', None, {}),
    ('Rainer Maria Rilke', 'neue gedichte', 'de', 'poems', 'Philosophy', 'Gedicht', 33863, {'work': 'Neue Gedichte'}),
    ('Rainer Maria Rilke', 'stunden', 'de', 'poems', 'Philosophy', 'Gedicht', 24288, {'work': 'Das Stunden-Buch'}),
    ('Rainer Maria Rilke', 'buch der bilder', 'de', 'poems', 'Philosophy', 'Gedicht', 34521, {'work': 'Das Buch der Bilder'}),
    ('Rainer Maria Rilke', 'duineser', 'de', 'poems', 'Philosophy', 'Elegie', None, {}),
    ('Rainer Maria Rilke', 'sonette an orpheus', 'de', 'poems', 'Philosophy', 'Sonett', None, {'num': 'poems'}),
    ('Rainer Maria Rilke', 'frühe gedichte', 'de', 'poems', 'Philosophy', 'Gedicht', None, {}),
    ('Johann Wolfgang von Goethe', 'gedichte', 'de', 'poems', 'Nature', 'Gedicht', None, {'n': 3}),
    ('Johann Wolfgang von Goethe', 'divan', 'de', 'poems', 'Love', 'Gedicht', 2319, {'work': 'West-östlicher Divan'}),
    ('Johann Wolfgang von Goethe', 'balladen', 'de', 'poems', 'Nature', 'Ballade', None, {}),
    ('Friedrich Hölderlin', 'gedichte', 'de', 'poems', 'Philosophy', 'Gedicht', None, {'n': 2}),
    ('Joseph von Eichendorff', 'gedichte', 'de', 'poems', 'Nature', 'Gedicht', None, {'n': 2}),
    ('Friedrich Schiller', 'gedichte', 'de', 'poems', 'Philosophy', 'Gedicht', None, {'n': 3}),
    ('Eduard Mörike', 'gedichte', 'de', 'poems', 'Nature', 'Gedicht', None, {'n': 2}),
    ('Novalis', 'hymnen an die nacht', 'de', 'titled_prose', 'Philosophy', 'Hymne', 43821, {'work': 'Hymnen an die Nacht', 'num': 'poems'}),
    ('Georg Trakl', 'gedichte', 'de', 'poems', 'Nature', 'Gedicht', 40221, {'work': 'Gedichte'}),
    ('Georg Trakl', 'sebastian im traum', 'de', 'poems', 'Nature', 'Gedicht', None, {}),
    ('Charles Baudelaire', 'fleurs du mal', 'fr', 'poems', 'Love', 'Poème', 6099, {'work': 'Les Fleurs du mal'}),
    ('Charles Baudelaire', 'petits poèmes en prose', 'fr', 'titled_prose', 'Philosophy', 'Poème en prose', None, {}),
    ('Paul Verlaine', 'oeuvres complètes', 'fr', 'poems', 'Love', 'Poème', 15112, {}),
    ('Arthur Rimbaud', 'poésies', 'fr', 'poems', 'Nature', 'Poème', None, {'n': 2}),
    ('Giacomo Leopardi', 'canti', 'it', 'poems', 'Philosophy', 'Canto', 55236, {'work': 'Canti'}),
    ('Francesco Petrarca', 'rime', 'it', 'poems', 'Love', 'Sonetto', None, {'num': 'poems'}),
    ('William Wordsworth', 'lyrical ballads', 'en', 'poems', 'Nature', 'Poem', None, {'n': 3, 'exclude': ['marinere', 'mariner', 'foster-mother', 'nightingale', 'dungeon', 'love']}),
    ('William Wordsworth', 'poems', 'en', 'poems', 'Nature', 'Poem', None, {'n': 3}),
    ('John Keats', '1820', 'en', 'poems', 'Nature', 'Poem', 23684, {'work': 'Poems Published in 1820'}),
    ('John Keats', 'poems', 'en', 'poems', 'Nature', 'Poem', None, {'n': 2}),
    ('Percy Bysshe Shelley', 'complete poetical works', 'en', 'poems', 'Philosophy', 'Poem', 4800, {}),
    ('Lord Byron', 'hebrew melodies', 'en', 'poems', 'Love', 'Poem', None, {}),
    ('William Blake', 'songs of innocence', 'en', 'poems', 'Philosophy', 'Poem', 1934, {'work': 'Songs of Innocence and of Experience'}),
    ('William Blake', 'poems', 'en', 'poems', 'Philosophy', 'Poem', None, {'n': 2}),
    ('W. B. Yeats', 'wind among the reeds', 'en', 'poems', 'Love', 'Poem', 32233, {'work': 'The Wind Among the Reeds'}),
    ('W. B. Yeats', 'wild swans at coole', 'en', 'poems', 'Philosophy', 'Poem', 32491, {'work': 'The Wild Swans at Coole'}),
    ('W. B. Yeats', 'collected works', 'en', 'poems', 'Philosophy', 'Poem', 49608, {}),
    ('W. B. Yeats', 'poems', 'en', 'poems', 'Philosophy', 'Poem', None, {'n': 2}),
    ('A. E. Housman', 'shropshire lad', 'en', 'poems', 'Nature', 'Poem', 5720, {'num': 'poems', 'work': 'A Shropshire Lad'}),
    ('Thomas Hardy', 'wessex poems', 'en', 'poems', 'Philosophy', 'Poem', 3167, {'work': 'Wessex Poems'}),
    ('Thomas Hardy', 'satires of circumstance', 'en', 'poems', 'Philosophy', 'Poem', 2863, {'work': 'Satires of Circumstance'}),
    ('Thomas Hardy', 'poems of the past', 'en', 'poems', 'Philosophy', 'Poem', None, {}),
    ('Rudyard Kipling', 'barrack-room ballads', 'en', 'poems', 'Philosophy', 'Poem', 2819, {'work': 'Barrack-Room Ballads'}),
    ('Rudyard Kipling', 'seven seas', 'en', 'poems', 'Philosophy', 'Poem', None, {}),
    ('Sara Teasdale', 'rivers to the sea', 'en', 'poems', 'Love', 'Poem', 596, {'work': 'Rivers to the Sea'}),
    ('Sara Teasdale', 'love songs', 'en', 'poems', 'Love', 'Poem', 442, {'work': 'Love Songs'}),
    ('Gerard Manley Hopkins', 'poems', 'en', 'poems', 'Nature', 'Poem', 22403, {'work': 'Poems (1918)'}),
    ('Christina Rossetti', 'goblin market', 'en', 'poems', 'Philosophy', 'Poem', 16950, {}),
    ('Walt Whitman', 'leaves of grass', 'en', 'poems', 'Philosophy', 'Poem', 1322, {'work': 'Leaves of Grass'}),
    ('John Donne', 'poems', 'en', 'poems', 'Love', 'Poem', 48688, {'work': 'The Poems of John Donne (1912), vol. I'}),
    ('Alfred Lord Tennyson', 'poems', 'en', 'poems', 'Philosophy', 'Poem', None, {'n': 2}),
    ('Alfred Lord Tennyson', 'in memoriam', 'en', 'poems', 'Philosophy', 'Poem', None, {'num': 'poems'}),
    ('Robert Frost', 'north of boston', 'en', 'poems', 'Nature', 'Poem', None, {'skip': True}),
]


def surname(author):
    return fold(author.replace('Lord ', '').split()[-1])


def name_ok(text, author):
    t = fold(text)
    toks = [fold(x) for x in author.replace('Lord ', '').split() if len(x) > 2 and x.lower() not in ('von', 'van', 'de', 'la', 'du')]
    return all(x in t for x in [toks[0], toks[-1]]) if len(toks) > 1 else (toks[0] in t if toks else True)


CATALOG = None


def catalog():
    global CATALOG
    if CATALOG is not None:
        return CATALOG
    CATALOG = []
    for url in ['https://gutenberg.pglaf.org/GUTINDEX.ALL', 'https://aleph.gutenberg.org/GUTINDEX.ALL', 'https://mirror.csclub.uwaterloo.ca/gutenberg/GUTINDEX.ALL', 'https://www.gutenberg.org/dirs/GUTINDEX.ALL']:
        try:
            raw = get(url, tries=1, timeout=90).decode('utf-8', 'replace')
        except Exception as e:  # noqa: BLE001
            log(f'    catalog {url}: {e}')
            continue
        lines = raw.split('\n')
        for i, l in enumerate(lines):
            m = re.match(r'^(\S.*?)\s{2,}(\d{1,6})\s*$', l)
            if not m:
                continue
            entry = m.group(1)
            j = i + 1
            lang = ''
            while j < len(lines) and lines[j].startswith(' ') and j < i + 6:
                lm = re.search(r'\[Language:\s*([^\]]+)\]', lines[j])
                if lm:
                    lang = lm.group(1).strip().lower()
                elif not lines[j].strip().startswith('['):
                    entry += ' ' + lines[j].strip()
                j += 1
            CATALOG.append((int(m.group(2)), fold(entry), lang))
        log(f'    catalog from {url}: {len(CATALOG)} entries')
        break
    return CATALOG


LANGS = {'de': 'german', 'fr': 'french', 'it': 'italian', 'en': '', 'zh': 'chinese', 'da': 'danish'}


def catalog_ids(author, words, lang, n):
    cat = catalog()
    sn = surname(author)
    ws = [fold(w) for w in words.split()]
    want = LANGS.get(lang, '')
    hits = []
    for gid, entry, l in cat:
        by = entry.split(', by ')
        if len(by) < 2 or sn not in by[-1] or not name_ok(by[-1], author):
            continue
        if not all(w in by[0] for w in ws):
            continue
        if want and want not in l:
            continue
        if not want and l and 'english' not in l:
            continue
        if re.search(r'\b(vol(ume)?|band|teil|tome)\b', by[0]) and n == 1:
            pass
        hits.append(gid)
    return sorted(set(hits))[:n]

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
    m = re.search(r'\*END\*?\s*THE SMALL PRINT[^\n]*\n', t, re.I)
    if m:
        t = t[m.end():]
    m = re.search(r'\n\s*End of (the )?Project Gutenberg', t, re.I)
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


SKIP_TITLES = re.compile(r'^(inhalt|inhaltsverzeichnis|contents|table des mati|table|indice|index|vorwort|vorrede des herausgebers|anmerkung|fußnote|fussnote|notes?\b|nachwort|einleitung|errata|druckfehler|transcriber|produced by|end of|preface|préface|prefazione|introduction|dedication|widmung|by:?$|von$|par$|di$|\*|\[|\(\d)', re.I)
BOILER = re.compile(r'gutenberg|e-?texts?\b|small print|copyright|transcriber|produced by|proofread|www\.|https?:|isbn|all rights|printed (in|by)|verlag|druck von|imprimerie|tipografia|macmillan|publishers?\b|london:|new york:|leipzig\b', re.I)
SECTION_WORDS = re.compile(r'^(PART|BOOK|BUCH|ERSTES|ZWEITES|DRITTES|VIERTES|FÜNFTES|TEIL|THEIL|LIVRE|PARTIE|SECTION|SERIES|SONNETS|SONGS|LIEDER|GEDICHTE|POEMS|LYRISCHES|DIE HEIMKEHR|AUS DER HARZREISE|DIE NORDSEE|HEIMKEHR|TRAUMBILDER|ROMANZEN|SONETTE|NEUE|BALLADEN|ODES?\b|ELEGIES|EPIGRAMS|LYRICS|MISCELLANEOUS|JUVENILIA|SPLEEN ET IDÉAL|TABLEAUX|LE VIN|RÉVOLTE|LA MORT|FLEURS DU MAL)', re.I)
ORPHANS = {}
NUMERAL = re.compile(r'^\s*([IVXLCDM]+|\d{1,4})\s*\.?\s*$')


def is_title_block(gap, lines, min_gap):
    if gap < min_gap or len(lines) > 2:
        return False
    for l in lines:
        s = l.strip()
        if len(s) > 72 or s.endswith((',', ';', ':', '-')):
            return False
    return True


def heading_like(block):
    gap, lines = block
    if len(lines) != 1 or not is_title_block(gap, lines, 1):
        return False
    t = lines[0].strip()
    return bool(NUMERAL.match(t)) or (t.isupper() and len(t) > 2)


def prose_like(lines):
    ls = [l.strip() for l in lines if l.strip()]
    if len(ls) < 4:
        return False
    longish = sum(1 for l in ls if len(l) >= 55) / len(ls)
    lower = sum(1 for l in ls[1:] if l[:1].islower()) / max(1, len(ls) - 1)
    return longish > 0.6 and lower > 0.3


EXCLUDE = []


DROPPED = []


def drop_reason(section, title, body, author, work, prose):
    if SKIP_TITLES.match(title.strip('_ ')) or SKIP_TITLES.match(section or 'x'):
        return 'if SKIP_TITLES.match(title.strip(_ )) or SKIP_TITLES.match'
    verse = [l for l in body if l.strip()]
    if not verse:
        return 'if not verse:'
    joined = title + ' ' + ' '.join(verse)
    if re.search(r'gutenberg|e-?texts?\b|small print', joined, re.I):
        return 'if re.search(rgutenberg|e-?texts?\\b|small print, joined, r'
    if len(verse) < 12 and BOILER.search(joined):
        return 'if len(verse) < 12 and BOILER.search(joined):'
    if fold(title.strip(' .')) == fold(work) and len(verse) < 6:
        return 'if fold(title.strip( .)) == fold(work) and len(verse) < 6:'
    if fold(title.strip(' .')) in (fold(author), fold(author.split()[-1])) or (len(title) < 40 and name_ok(title, author)):
        return 'if fold(title.strip( .)) in (fold(author), fold(author.spl'
    if re.match(r'^(editorial|poems?$|by$|edited|the world.s classics)', fold(title.strip(' .:'))):
        return 'if re.match(r^(editorial|poems?$|by$|edited|the world.s cla'
    caps = sum(1 for l in verse if l.strip().isupper()) / len(verse)
    if caps >= 0.5 or (len(verse) <= 4 and caps >= 0.25):
        return 'if caps >= 0.5 or (len(verse) <= 4 and caps >= 0.25):'
    if len(re.findall(r'\b(price|cloth|crown 8vo|8vo|12mo|post free|illustrated|vols?\.|net\b|\d+s\. ?\d*d\.?)', joined, re.I)) >= 2:
        return 'if len(re.findall(r\\b(price|cloth|crown 8vo|8vo|12mo|post f'
    if any(x and (fold(title).strip(' .') == x or (len(x) > 6 and x in fold(title))) for x in EXCLUDE):
        return 'if any(x and (fold(title).strip( .) == x or (len(x) > 6 an'
    if not prose:
        if len(verse) < 3 and len(' '.join(verse)) < 80:
            return 'if len(verse) < 3 and len( .join(verse)) < 80:'
        avg = sum(len(l.strip()) for l in verse) / len(verse)
        if avg > 75 or len(verse) > 900 or prose_like(verse):
            return 'if avg > 75 or len(verse) > 900 or prose_like(verse):'
        pages = sum(1 for l in verse if re.search(r'\s\d{1,3}\s*$', l))
        if pages > len(verse) * 0.3:
            return 'if pages > len(verse) * 0.3:'
    elif len(' '.join(verse)) < 200:
        return 'prose unit under 200 characters'
    return ''


def split_titled(text, author, work, src, lang, cat, kind, prose, numbered='stanzas'):
    bl = [b for b in blocks_of(text) if not re.match(r'^\s*(\[|\(\d+\)|\*\s*\*)', b[1][0])]
    units, section, title, body = [], '', None, []

    def flush():
        if title is not None and body:
            units.append((section, title, body[:]))

    i = 0
    while i < len(bl):
        gap, lines = bl[i]
        first = lines[0].strip()
        is_num = len(lines) == 1 and bool(NUMERAL.match(first))
        if is_num and numbered == 'stanzas' and title is not None:
            if body:
                body.append('')
            body.append(first)
            i += 1
            continue
        if is_num and numbered == 'poems' and title is not None and gap >= 1:
            flush()
            title, body = first, []
            i += 1
            continue
        if is_title_block(gap, lines, 2):
            nxt = bl[i + 1] if i + 1 < len(bl) else None
            nxt2 = bl[i + 2] if i + 2 < len(bl) else None
            if prose and nxt and nxt2 and not is_num and len(nxt[1]) == 1 and len(nxt[1][0].strip()) <= 70 and not NUMERAL.match(nxt[1][0]):
                nx2 = bl[i + 3] if NUMERAL.match(nxt2[1][0]) and i + 3 < len(bl) else nxt2
                if len(nx2[1]) >= 2 or len(nx2[1][0]) > 80:
                    flush()
                    section = ' '.join(x.strip() for x in lines).rstrip('.')
                    title, body = None, []
                    i += 1
                    continue
            if nxt and nxt2 and not is_num and heading_like(nxt) and not heading_like(nxt2):
                nxt_num = bool(NUMERAL.match(nxt[1][0]))
                if nxt_num and numbered == 'poems':
                    flush()
                    section = ' '.join(x.strip() for x in lines).rstrip('.')
                    title, body = None, []
                    i += 1
                    continue
                if not nxt_num and first.isupper() and nxt[1][0].strip().isupper() and SECTION_WORDS.match(first):
                    flush()
                    section = ' '.join(x.strip() for x in lines).rstrip('.')
                    title, body = nxt[1][0].strip(), []
                    i += 2
                    continue
            flush()
            title, body = ' '.join(x.strip() for x in lines), []
            i += 1
            continue
        if title is None:
            ORPHANS[work] = ORPHANS.get(work, 0) + len(lines)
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
        why = drop_reason(section, title, body, author, work, prose)
        if why:
            DROPPED.append(f'{author} | {work} | {title[:50]} | {why} | {next((l.strip() for l in body if l.strip()), "")[:60]}')
            continue
        verse = [l for l in body if l.strip()]
        t = title.strip()
        if NUMERAL.match(t):
            t = f'{section or work} {t.rstrip(".")}'
        t = t.rstrip('.').strip('_ ')
        if add(author, work, t, body, src, lang, cat, kind):
            kept += 1
    return kept


def roman_int(r):
    v = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
    total = 0
    for i, ch in enumerate(r):
        x = v[ch]
        total += -x if i + 1 < len(r) and v[r[i + 1]] > x else x
    return total


def split_aphorisms(text, author, work, src, lang, cat, kind, roman=False):
    lines = [clean_line(l) for l in text.split('\n')]
    num_line = re.compile(r'^\s*(\d{1,4}|[IVXLC]{1,7})\s*\.?\s*$' if roman else r'^\s*(\d{1,4})\s*\.?\s*$')
    num_start = re.compile(r'^\s*(\d{1,4}|[IVXLC]{1,7})\.(?:\s+|\s*—\s*)(\S.*)$' if roman else r'^\s*(\d{1,4})\.\s+(\S.*)$')
    if roman:
        # translations: drop the translator's bracketed notes
        out, held = [], None
        for l in lines:
            st = l.strip()
            if held is None and st.startswith('['):
                held = []
            if held is not None:
                held.append(l)
                if st.endswith(']'):
                    held = None
                    out.append('')
                elif len(held) > 12:        # not a note after all
                    out += held
                    held = None
                continue
            out.append(l)
        if held:
            out += held
        lines = out
    units, cur, n_cur, last, section, pending_head = [], [], None, 0, '', ''
    for idx, l in enumerate(lines):
        m = num_line.match(l) or num_start.match(l)
        if m and num_start.match(l) and not num_line.match(l) and re.match(r'(Hauptst|Buch\b|Theil|Teil\b|Abth|Abschnitt|Capitel|Kapitel|Livre|Partie|Chapitre|Sprüche|Spruche)', num_start.match(l).group(2)):
            pending_head = l.strip()
            continue
        if m:
            n = int(m.group(1)) if m.group(1).isdigit() else roman_int(m.group(1))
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
        if s and idx > 0 and not lines[idx - 1].strip() and (idx + 1 < len(lines) and not lines[idx + 1].strip()) and not re.match(r'^\d', s) and (
                (s.isupper() and len(s) < 80) or re.search(r'(Hauptst|Buch|Theil|Abtheilung|Livre|Partie|Chapitre|Maximes|Réflexions|Sprüche)', s) or (len(s) <= 45 and s.endswith('.') and len(s.split()) <= 6)):
            pending_head = s
        if n_cur is not None:
            cur.append(l)
    if n_cur is not None:
        units.append((section_for, n_cur, cur))
    # numbering may restart; the longest run is the main sequence
    groups, g = [], -1
    for u in units:
        if u[1] == 1 or g < 0:
            groups.append([])
            g += 1
        groups[g].append(u)
    main = max(range(len(groups)), key=lambda i: len(groups[i])) if groups else 0
    tagged = [(gi, u) for gi, grp in enumerate(groups) for u in grp]
    kept = 0
    for gi, (section, n, body) in tagged:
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
        label = {'Maxime': 'Maxime', 'Pensée': 'Pensée'}.get(kind) or work
        sec = section.strip(' .') if section and fold(section) not in fold(work) else ''
        if gi == main or len(groups) == 1:
            t = f'{label} {n}'
        else:
            t = f'{sec} {n}' if sec else f'{label}, Teil {gi + 1}, {n}'
        w = f'{work} · {sec}' if sec else work
        if add(author, w, t, paras, src, lang, cat, kind):
            ITEMS[author][-1]['_k'] = ('a', work, gi - main, n)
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
    kept = 0
    for t, b in units:
        if add(author, 'La Divina Commedia', t, b, src, lang, cat, kind):
            ITEMS[author][-1]['_k'] = ('d', t)
            kept += 1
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
    kept = 0
    for t, b in units:
        if add(author, '道德經 (Daodejing)', t, b, src, lang, cat, kind):
            ITEMS[author][-1]['_k'] = ('c', cn_int(t[1:-1]))
            kept += 1
    return kept


def cn_int(s):
    d = {'〇': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
    if s == '十':
        return 10
    if '十' in s:
        a, b = s.split('十')
        return (d.get(a, 1) if a else 1) * 10 + (d.get(b, 0) if b else 0)
    return d.get(s, 0)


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


def fetch_book(gid):
    repo = gitenberg_repo(gid=gid)
    if repo:
        try:
            raw = gitenberg_text(repo)
            if raw:
                return raw, 'GITenberg'
        except Exception as e:  # noqa: BLE001
            log(f'    gitenberg download failed: {e}')
    raw = mirror_text(gid)
    return (raw, 'mirror') if raw else (None, '')


def author_ok(raw, author):
    head = raw[:12000].decode('utf-8', 'replace')
    sn = surname(author)
    m = re.search(r'^Author:\s*(.+)$', head, re.M)
    if m:
        return sn in fold(m.group(1)) and name_ok(m.group(1), author)
    return sn in fold(head)


NOT_AUTHOR_PART = re.compile(r"(translator|traducteur|übersetzer|preface|préface|vorwort des|foreword|introduction by|editor|herausgeber|note on the|bibliograph|index|contents|table des|inhalt)", re.I)


def explode_paragraphs(author, work, chapter, paras, src, lang, cat, kind):
    """One passage per paragraph of a prose work, titled by its chapter, so each keeps its place."""
    kept, k = 0, 0
    if chapter and NOT_AUTHOR_PART.search(chapter):
        DROPPED.append(f'{author} | {work} | {chapter[:50]} | front matter by someone else | ')
        return 0
    for p in paras:
        p = p.strip()
        if len(p) < 220 or len(p) > 3500:
            continue
        letters = sum(1 for ch in p if ch.isalpha())
        if letters < 0.72 * len(p):          # formulas, tables, indexes
            continue
        if re.search(r'gutenberg|e-?text|transcriber|copyright', p, re.I):
            continue
        k += 1
        t = f'{chapter} · {k}' if chapter else f'{work} · {k}'
        if add(author, work, t, [p], src, lang, cat, kind):
            kept += 1
    return kept


def split_paragraphs(text, author, work, src, lang, cat, kind):
    chapter, buf, paras, kept = '', [], [], 0
    blocks = blocks_of(text)
    for gap, lines in blocks:
        first = lines[0].strip()
        if len(lines) <= 2 and len(first) < 80 and not first.endswith((',', ';')) and (gap >= 2 or first.isupper() or re.match(r'^(chapter|chapitre|kapitel|lecture|leçon|part|partie|teil|§|[IVXLC]+\.?\s)', first, re.I)):
            head = ' '.join(l.strip() for l in lines).strip(' .')
            if not paras and chapter and len(chapter) < 40:
                chapter = f'{chapter}: {head}'            # "CHAPTER I" followed by its title
                continue
            if paras:
                kept += explode_paragraphs(author, work, chapter, paras, src, lang, cat, kind)
            chapter, paras = head, []
            if SKIP_TITLES.match(chapter) or re.search(r'(rights of translation|all rights|^by\b|f\.r\.s|printed|copyright)', chapter, re.I):
                chapter = ''
            continue
        paras.append(' '.join(l.strip() for l in lines))
    if paras:
        kept += explode_paragraphs(author, work, chapter, paras, src, lang, cat, kind)
    return kept


def gutenberg():
    done = set()
    for author, words, lang, parser, cat, kind, gid, opt in G:
        if opt.get('skip'):
            continue
        t0 = time.time()
        ids = [gid] if gid else catalog_ids(author, words, lang, opt.get('n', 1))
        if not ids:
            log(f'  - {author} / {words}: not found in the catalog')
            continue
        for bid in ids:
            if bid in done:
                continue
            done.add(bid)
            raw, via = fetch_book(bid)
            if raw is None:
                log(f'  - {author} / #{bid}: could not download')
                continue
            if not gid and not author_ok(raw, author):
                log(f'  - {author} / #{bid}: rejected, different author')
                continue
            text = strip_gutenberg(raw)
            m = re.search(r'^Title:\s*(.+)$', raw[:12000].decode('utf-8', 'replace'), re.M)
            title = m.group(1).strip() if m else words
            work = opt.get('work') or re.sub(r'\s*\(.*?\)', '', re.split(r'[:;]', title)[0]).strip()
            src = f'Project Gutenberg #{bid}'
            EXCLUDE[:] = opt.get('exclude', [])
            if parser == 'poems':
                k = split_titled(text, author, work, src, lang, cat, kind, prose=False, numbered=opt.get('num', 'stanzas'))
            elif parser == 'titled_prose':
                k = split_titled(text, author, work, src, lang, cat, kind, prose=True, numbered=opt.get('num', 'stanzas'))
            elif parser == 'aphorisms':
                k = split_aphorisms(text, author, work, src, lang, cat, kind)
            elif parser == 'dante':
                k = split_dante(text, author, work, src, lang, cat, kind)
            elif parser == 'daodejing':
                k = split_daodejing(text, author, work, src, lang, cat, kind)
            elif parser == 'paragraphs':
                k = split_paragraphs(text, author, work, src, lang, cat, kind)
            else:
                k = 0
            items = [x for x in ITEMS.get(author, []) if x['src'] == src]
            sample = ' || '.join(f"{x['t'][:40]}: {next((l for l in x['x'] if l.strip()), '')[:50].strip()}" for x in (items[:3] + items[len(items) // 2:len(items) // 2 + 1]))
            dropped = sum(1 for d in DROPPED if d.startswith(f'{author} | {work} |'))
            log(f'  + {author} / "{title[:60]}" (#{bid}, {via}): {k} kept, {dropped} dropped, {ORPHANS.get(work, 0)} untitled lines ({time.time() - t0:.0f}s)  e.g. {sample}')


# ---------------------------------------------------------------- Wittgenstein's Tractatus (wittgensteinproject.org)
from html.parser import HTMLParser


class Blocks(HTMLParser):
    """Text of each block element in order; footnotes, edit links and tables of contents left out."""
    BLOCK = ('p', 'dd', 'dt', 'li', 'h2', 'h3', 'h4', 'div', 'td', 'tr', 'blockquote')
    VOID = ('br', 'img', 'hr', 'wbr', 'input', 'meta', 'link')

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.cur, self.stack = [], '', []

    def skipping(self):
        return any(f for _, f in self.stack)

    def flush(self):
        if self.cur.strip() and not self.skipping():
            self.out.append(self.cur)
        self.cur = ''

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            if tag == 'br' and not self.skipping():
                self.cur += '\n'
            return
        cls = dict(attrs).get('class', '') or ''
        if tag in self.BLOCK:
            self.flush()
        self.stack.append((tag, tag in ('sup', 'style', 'script') or bool(re.search(r'(reference|noprint|editsection|\btoc\b|navbox|mw-cite|catlinks)', cls))))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.VOID or not any(t == tag for t, _ in self.stack):
            return
        if tag in self.BLOCK:
            self.flush()
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                break

    def handle_data(self, data):
        if not self.skipping():
            self.cur += data


TRACTATUS = re.compile(r'^\s*(\d(?:\.\d{1,7})?)\s+(\S.*)$', re.S)


def mw_page(api, page):
    d = get(api + '?' + urllib.parse.urlencode({'action': 'parse', 'page': page, 'prop': 'text', 'format': 'json', 'formatversion': 2, 'redirects': 1}), as_json=True, timeout=90)
    return (d.get('parse') or {}).get('text', '')


def propositions(html_text):
    b = Blocks()
    b.feed(html_text)
    props, cur = {}, None
    for blk in b.out:
        t = re.sub(r'[ \t]+', ' ', blk).strip()
        m = TRACTATUS.match(t)
        if m and (cur is None or m.group(1) not in props):
            cur = m.group(1)
            props[cur] = [m.group(2).strip()]
        elif cur and t and not re.match(r'^(\d+|[IVX]+)$', t):
            props[cur].append(t)
    return props


def tractatus():
    api = 'https://www.wittgensteinproject.org/w/api.php'
    try:
        de = mw_page(api, 'Logisch-philosophische Abhandlung')
    except Exception as e:  # noqa: BLE001
        log(f'  ! Wittgenstein Project: {e}')
        return
    os.makedirs('library/debug-tr', exist_ok=True)
    open('library/debug-tr/tractatus-de.html', 'w', encoding='utf-8').write(de[:40000])
    props = propositions(de)
    kept = 0
    for num, paras in props.items():
        lines = []
        for p in paras:
            lines += [x.strip() for x in p.split('\n') if x.strip()] + ['']
        if add('Ludwig Wittgenstein', 'Logisch-philosophische Abhandlung (Tractatus, 1921)', num, lines[:-1], 'Wittgenstein Project: Logisch-philosophische Abhandlung', 'de', 'Philosophy', 'Satz'):
            ITEMS['Ludwig Wittgenstein'][-1]['_k'] = ('t', num)
            kept += 1
    log(f'  + Ludwig Wittgenstein / Tractatus (German): {kept} propositions')
    try:
        en = mw_page(api, 'Tractatus Logico-Philosophicus (English)')
        tp = propositions(en)
    except Exception as e:  # noqa: BLE001
        log(f'  ! Tractatus English: {e}')
        tp = {}
    n = 0
    for it in ITEMS.get('Ludwig Wittgenstein', []):
        k = it.get('_k')
        if k and k[0] == 't' and k[1] in tp:
            x = []
            for p in tp[k[1]]:
                x += [y.strip() for y in p.split('\n') if y.strip()] + ['']
            it.setdefault('tr', []).append({'l': 'en', 'n': 'Tr. C. K. Ogden and F. P. Ramsey (1922), Wittgenstein Project', 'x': x[:-1]})
            n += 1
    log(f'  + Ludwig Wittgenstein [en] Ogden/Ramsey: {n} propositions matched')


# ---------------------------------------------------------------- Perseus (TEI)
NS = '{http://www.tei-c.org/ns/1.0}'
SKIP_TAGS = {'note', 'bibl', 'head', 'ref', 'del', 'gap', 'figure', 'label'}
PERSEUS = [
    # author, repo, path glob, work label, depth, title pattern, lang, cat, kind
    ('Marcus Aurelius', 'canonical-greekLit', 'data/tlg0562/tlg001', 'Τὰ εἰς ἑαυτόν (Meditations)', 2, '{0}.{1}', 'grc', 'Philosophy', 'Ὑπόμνημα'),
    ('Epictetus', 'canonical-greekLit', 'data/tlg0557/tlg002', 'Ἐγχειρίδιον (Enchiridion)', 1, '{0}', 'grc', 'Philosophy', 'Chapter'),
    ('Plato', 'canonical-greekLit', 'data/tlg0059/tlg002', 'Ἀπολογία Σωκράτους (Apology)', 1, '{0}', 'grc', 'Philosophy', 'Section'),
    ('Plato', 'canonical-greekLit', 'data/tlg0059/tlg011', 'Συμπόσιον (Symposium)', 1, '{0}', 'grc', 'Love', 'Section'),
    ('Catullus', 'canonical-latinLit', 'data/phi0472/phi001', 'Carmina', 2, 'Carmen {1}', 'la', 'Love', 'Carmen'),
    ('Horace', 'canonical-latinLit', 'data/phi0893/phi001', 'Carmina (Odes)', 2, '{0}.{1}', 'la', 'Philosophy', 'Ode'),
    ('Virgil', 'canonical-latinLit', 'data/phi0690/phi001', 'Eclogae', 1, 'Ecloga {0}', 'la', 'Nature', 'Ecloga'),
    ('Seneca', 'canonical-latinLit', 'data/phi1017/phi015', 'Epistulae morales ad Lucilium', 2, 'Epistula {1}', 'la', 'Philosophy', 'Epistula'),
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
                ITEMS[author][-1]['_k'] = ('p', work) + tuple(int(x) if str(x).isdigit() else x for x in p)
                kept += 1
        log(f'  + {author} / {work} ({f}; structure {" > ".join(sub)}): {kept}')


# ---------------------------------------------------------------- Wikisource (fetched by tools/wikisource.py)
COLLECTION = re.compile(r'^(Gedichte|Neue Gedichte|Lieder|Balladen|Sonette|Elegien|Oden|Hymnen|Epigramme|Xenien|Zahme Xenien|West-östlicher Divan|Buch der Lieder|Romanzero|Das Stunden-?[Bb]uch|Das Buch der Bilder|Duineser Elegien|Die Sonette an Orpheus|Lyrische|Galgenlieder|Palmström|Die Nordsee|Neuer Frühling|Liebesfrühling|Kindertotenlieder|Gesänge|Hymnen an die Nacht)', re.I)
NOT_WORKS = re.compile(r'(Anthologie|Anthology|Encyclop|Dictionary of National Biography|Essays? and Studies|^Letters?\b|Contre Sainte-Beuve|Discorso|Considerazioni|Biographie|Biography|Lebensbild|Erinnerungen|Denkmal|Memoiren|Jubel|Briefe|Brief an|Culture des idées|Livre des masques|on Kean|Sanchini)', re.I)
PERIODICAL = re.compile(r'(Gartenlaube|/Heft \d|\bHeft \d+$|Jahrgang|Zeitung|Zeitschrift|Journal|Magazin|Revue|Illustrirte|Kalender|Volksblatt|Wochenblatt|Anthologie|Hausschatz|Deutsches Lesebuch|Lesebuch|Liederbuch|Sammlung deutscher)', re.I)
PLAYS = re.compile(r'( – Teil \d|Iphigenie|Karlos|Carlos|Wallenstein|Die Räuber|Kabale|Fiesko|Maria Stuart|Jungfrau von Orleans|Braut von Messina|Wilhelm Tell|Demetrius|Faust|Torquato Tasso|Egmont|Götz von|Clavigo|Stella\b|Pandora|Natürliche Tochter|Nathan|Prinz von Homburg|Penthesilea|Käthchen|Hernani|Ruy Blas|Cromwell|Comus|Samson Agonistes|Remorse|Zapolya)', re.I)
def wikisource(langs):
    d = 'sources/wikisource'
    if not os.path.isdir(d):
        log('  - no Wikisource cache yet')
        return
    for f in sorted(os.listdir(d)):
        if not f.endswith('.json'):
            continue
        data = json.load(open(os.path.join(d, f), encoding='utf-8'))
        lang = data['lang']
        if lang not in langs:
            continue
        author, cat, kind, prose = data['author'], data['cat'], data['kind'], data.get('mode') == 'prose'
        kept = 0
        before = len(DROPPED)
        # pages that split into many short speeches are plays, not poems
        per_page = {}
        for it in data['items']:
            per_page.setdefault(it['page'], []).append(it)
        drama_pages = set()
        for pg, its in per_page.items():
            if len(its) < 10:
                continue
            speaker = sum(1 for x in its if re.match(r'^[A-ZÄÖÜ][\w’\-]+( [A-ZÄÖÜ][\w’\-]+)?\.$', x['title'].strip()) or x['title'].strip().isupper())
            short = sorted(len([l for l in x['lines'] if l.strip()]) for x in its)[len(its) // 2]
            if speaker / len(its) > 0.5 and short < 10:
                drama_pages.add(pg)
        for it in data['items']:
            page = it['page']
            sn = fold(author.split()[-1])
            works_only = lang != 'de' or it.get('cat') or page in data.get('starts', []) or page.split('/')[0] in data.get('starts', []) or re.search(r'\([^)]*' + re.escape(sn), fold(page)) or COLLECTION.match(page.split('/')[0])
            if not works_only or NOT_WORKS.search(page):
                DROPPED.append(f'{author} | {page} | {it["title"][:50]} | not a page of the author\'s own works | ')
                continue
            last = page.split('/')[-1]
            mby = re.search(r'\b(par|von|by|di)\s+([A-ZÉÄÖÜŌŪ][^/]{2,60})$', last)
            if mby and sn not in fold(mby.group(2)):
                DROPPED.append(f'{author} | {page} | {it["title"][:50]} | written by someone else | ')
                continue
            if PERIODICAL.search(page) or PLAYS.search(page):
                DROPPED.append(f'{author} | {page} | {it["title"][:50]} | periodical or play page | ')
                continue
            if page in drama_pages:
                DROPPED.append(f'{author} | {page} | {it["title"][:50]} | drama page | ')
                continue
            title = re.sub(r'[\s.*]+$', '', it['title']).strip()
            title = re.sub(r'\s*\([^)]*\)\s*$', '', title) or title
            work = re.sub(r'\s*\([^)]*\)\s*$', '', page.split('/')[0]) if '/' in page else ''
            if fold(work) == fold(author):
                work = ''
            lines = [re.sub(r'^\s*\[\d+\]\s*', '', clean_line(l)) for l in it['lines']]
            base = re.sub(r'\s*\([^)]*\)\s*$', '', page.split('/')[-1]).strip()
            if re.match(r'^(hilfe|textdaten|inhalt|fertig|korrigiert)\b', fold(title)) or not re.search(r'[^\W\d_]', title):
                title = base
            first = next((i for i, l in enumerate(lines) if l.strip()), None)
            if first is not None:
                fl = re.sub(r'\W+', '', fold(lines[first]))
                if fl and fl in (re.sub(r'\W+', '', fold(title)), re.sub(r'\W+', '', fold(base))):
                    nxt = next((l for l in lines[first + 1:first + 2]), '')
                    # an untitled poem is named by its first line: keep that line in the poem when the verse runs on
                    runs_on = bool(nxt.strip()) and re.match(r'^\s*[a-zäöüßàâçéèêëîïôûù]', nxt) and re.search(r'[,;:–—-]\s*$|[^\W\d_]\s*$', lines[first])
                    after = lines[first + 2] if first + 2 < len(lines) else ''
                    if runs_on and not after.strip() and len(nxt.strip()) <= 45:
                        runs_on = False   # "Lyde," / "eine Erzählung." / blank: a title with its subtitle
                    title = lines[first].strip().rstrip('.,;:')
                    if not runs_on:
                        lines = lines[first + 1:]
                # a short lower-case line after the title, set off by a blank line, is a subtitle ("eine Romanze.", "am 3. September 1783.")
                f2 = next((i for i, l in enumerate(lines) if l.strip()), None)
                if f2 is not None and f2 + 1 < len(lines) and not lines[f2 + 1].strip() and len(lines[f2].strip()) <= 45 and re.match(r'^\s*[a-zäöüàâçéèêëîïôûù]', lines[f2]):
                    sub = lines[f2].strip().rstrip('.')
                    title = (title.rstrip(',') + ', ' + sub) if title.endswith(',') else f'{title} ({sub})'
                    lines = lines[f2 + 2:]
            if re.search(r'(auftritt|aufzug|\bszene\b|\bscene\b|\bakt\b|\bact\b|\bacte\b|scène|personen:|dramatis)', fold(title + ' ' + work + ' ' + ' '.join(lines[:2]))):
                DROPPED.append(f'{author} | {work} | {title[:50]} | drama scene | ')
                continue
            why = '' if prose else drop_reason('', title, lines, author, work, prose)
            if why:
                DROPPED.append(f'{author} | {work} | {title[:50]} | {why} | {next((l.strip() for l in lines if l.strip()), "")[:60]}')
                continue
            src = f'Wikisource ({lang}): {page}'
            if prose:
                kept += explode_paragraphs(author, work or title, title, [l for l in lines if l.strip()], src, lang, cat, kind)
                continue
            if add(author, work, title, lines, src, lang, cat, kind):
                kept += 1
        log(f'  + {author} ({lang}, Wikisource {data.get("fetched", "")}): {kept} kept, {len(DROPPED) - before} dropped of {len(data["items"])}')


# ---------------------------------------------------------------- aligned public-domain translations
# author of the originals, language of the translation, how to find the book, parser, translator to check, key mapping
TRANSLATIONS = [
    {'author': 'Dante Alighieri', 'lang': 'en', 'words': 'divine comedy', 'by': 'dante', 'translator': 'longfellow', 'parser': 'dante', 'n': 6},
    {'author': 'Marcus Aurelius', 'lang': 'en', 'words': 'thoughts', 'by': 'aurelius', 'translator': '', 'parser': 'aph_books', 'n': 3},
    {'author': 'Marcus Aurelius', 'lang': 'en', 'words': 'meditations', 'by': 'aurelius', 'translator': '', 'parser': 'aph_books', 'n': 3},
    {'author': 'Marcus Aurelius', 'lang': 'de', 'words': 'selbstbetrachtungen', 'by': 'aurelius', 'translator': '', 'parser': 'aph_books', 'n': 2},
    {'author': 'Epictetus', 'lang': 'en', 'words': 'enchiridion', 'by': 'epictetus', 'translator': '', 'parser': 'aph', 'n': 3},
    {'author': 'Epictetus', 'lang': 'de', 'words': 'handbüchlein', 'by': 'epiktet', 'translator': '', 'parser': 'aph', 'n': 2},
    {'author': 'Laozi', 'lang': 'de', 'words': 'tao', 'by': 'lao', 'translator': '', 'parser': 'aph', 'n': 3},
    {'author': 'Laozi', 'lang': 'en', 'words': 'tao', 'by': 'lao', 'translator': '', 'parser': 'legge', 'n': 3},
    {'author': 'Friedrich Nietzsche', 'lang': 'en', 'words': 'beyond good and evil', 'by': 'nietzsche', 'translator': '', 'parser': 'aph', 'n': 2, 'work': 'Jenseits von Gut und Böse'},
    {'author': 'Friedrich Nietzsche', 'lang': 'en', 'words': 'human', 'by': 'nietzsche', 'translator': '', 'parser': 'aph', 'n': 2, 'work': 'Menschliches, Allzumenschliches'},
    {'author': 'Friedrich Nietzsche', 'lang': 'en', 'words': 'twilight', 'by': 'nietzsche', 'translator': '', 'parser': 'aph', 'n': 2, 'work': 'Götzen-Dämmerung'},
    {'author': 'François de La Rochefoucauld', 'lang': 'en', 'words': 'maxims', 'by': 'rochefoucauld', 'translator': '', 'parser': 'aph', 'n': 3},
    {'author': 'François de La Rochefoucauld', 'lang': 'de', 'words': 'maximen', 'by': 'rochefoucauld', 'translator': '', 'parser': 'aph', 'n': 2},
    {'author': 'Blaise Pascal', 'lang': 'en', 'words': 'pensées', 'by': 'pascal', 'translator': '', 'parser': 'aph', 'n': 2},
    {'author': 'Catullus', 'lang': 'en', 'words': 'catullus', 'by': 'catullus', 'translator': '', 'parser': 'aph', 'n': 3},
    {'author': 'Horace', 'lang': 'en', 'words': 'odes', 'by': 'horace', 'translator': '', 'parser': 'aph_books', 'n': 3},
    {'author': 'Virgil', 'lang': 'en', 'words': 'eclogues', 'by': 'virgil', 'translator': '', 'parser': 'aph', 'n': 3},
    {'author': 'Seneca', 'lang': 'en', 'wikisource': 'seneca-en-tr.json', 'translator': 'gummere', 'parser': 'letters'},
]


def tr_units(spec, text):
    """Parse a translation into {key: lines}."""
    tmp = '__translation__'
    ITEMS.pop(tmp, None)
    SEEN.pop(tmp, None)
    out = {}
    if spec['parser'] == 'legge':
        # "1. 1. The Tao that can be trodden ..." starts chapter 1; later "2." lines are verses
        cur, n, last = [], None, 0
        for l in text.split('\n'):
            m = re.match(r'^\s*(?:Ch\.\s*)?(\d{1,2})\.\s+1\.\s+(.*)$', l)
            if m and int(m.group(1)) == last + 1:
                if n:
                    out[(0, n)] = cur
                n, last, cur = int(m.group(1)), int(m.group(1)), ['1. ' + m.group(2).strip()]
                continue
            if n:
                cur.append(l.strip())
        if n:
            out[(0, n)] = cur
        for k in list(out):
            paras, buf = [], []
            for l in out[k]:
                if l:
                    buf.append(l)
                elif buf:
                    paras += [' '.join(buf), '']
                    buf = []
            if buf:
                paras.append(' '.join(buf))
            out[k] = [p for p in paras][:-1] if paras and paras[-1] == '' else paras
        return out
    if spec['parser'] == 'dante':
        split_dante(text, tmp, '', '', 'en', 'Philosophy', 'Canto')
        book = fold(spec.get('_title', ''))
        cantica = next((c.capitalize() for c in ('inferno', 'purgatorio', 'paradiso') if c in book), '')
        for it in ITEMS.get(tmp, []):
            t = it['t']
            if t.startswith('Canto') and cantica:
                t = f'{cantica}, {t}'
            out[('d', t)] = it['x']
    else:
        split_aphorisms(text, tmp, 'T', '', 'en', 'Philosophy', 'x', roman=True)
        for it in ITEMS.get(tmp, []):
            k = it.get('_k')
            if k:
                out[k[2:]] = it['x']          # (group offset from main, n)
        # books: keep the group index too
        if spec['parser'] == 'aph_books':
            groups = {}
            for it in ITEMS.get(tmp, []):
                g, n = it['_k'][2], it['_k'][3]
                groups.setdefault(g, {})[n] = it['x']
            order = [groups[g] for g in sorted(groups)]
            # line the translation's numbered runs up with the original's books by size
            want = {}
            for it in ITEMS.get(spec['author'], []):
                k = it.get('_k')
                if k and k[0] == 'p' and len(k) >= 4 and isinstance(k[2], int):
                    want[k[2]] = want.get(k[2], 0) + 1
            nb = len(want)
            best, off = -1, 0
            for o in range(0, max(1, len(order) - nb + 1)):
                sc = sum(1 for b in range(1, nb + 1) if o + b - 1 < len(order) and abs(len(order[o + b - 1]) - want.get(b, 0)) <= max(2, want.get(b, 0) // 10))
                if sc > best:
                    best, off = sc, o
            out = {}
            for b in range(1, nb + 1):
                if off + b - 1 < len(order):
                    for n, x in order[off + b - 1].items():
                        out[('b', b, n)] = x
    ITEMS.pop(tmp, None)
    SEEN.pop(tmp, None)
    return out


def orig_key(spec, it):
    k = it.get('_k')
    if not k:
        return None
    p = spec['parser']
    if p == 'dante':
        return k
    if p == 'aph_books':
        if k[0] == 'p' and len(k) >= 4:              # Perseus book.chapter
            return ('b', k[2], k[3])
        return None
    if p in ('aph', 'letters', 'legge'):
        if k[0] == 'a':
            if spec.get('work') and k[1] != spec['work']:
                return None
            return (k[2], k[3]) if k[2] == 0 else None
        if k[0] == 'c':
            return (0, k[1])
        if k[0] == 'p':
            n = k[-1] if isinstance(k[-1], int) else None
            return (0, n) if n else None
    return None


def attach(spec, units, label):
    items = ITEMS.get(spec['author'], [])
    pairs = []
    for it in items:
        k = orig_key(spec, it)
        if k is not None and k in units:
            pairs.append((it, units[k]))
    want = sum(1 for it in items if orig_key(spec, it) is not None)
    if not want or len(pairs) < max(15 if want > 30 else 3, 0.15 * want):
        log(f'    {spec["author"]} [{spec["lang"]}] {label}: only {len(pairs)} of {want} matched, not used')
        return False
    ratios = sorted(len(' '.join(t)) / max(1, len(' '.join(it['x']))) for it, t in pairs)
    med = ratios[len(ratios) // 2]
    good = sum(1 for r in ratios if med / 2.2 <= r <= med * 2.2) / len(ratios)
    if good < 0.82:
        log(f'    {spec["author"]} [{spec["lang"]}] {label}: lengths disagree ({good:.0%} consistent), not used')
        return False
    for it, t in pairs:
        it.setdefault('tr', [])
        if not any(x['l'] == spec['lang'] for x in it['tr']):
            it['tr'].append({'l': spec['lang'], 'n': label, 'x': t})
    log(f'  + {spec["author"]} [{spec["lang"]}] {label}: {len(pairs)} of {want} passages get this translation ({good:.0%} consistent)')
    return True


def translations():
    for spec in TRANSLATIONS:
        if spec.get('wikisource'):
            f = os.path.join('sources/wikisource', spec['wikisource'])
            if not os.path.exists(f):
                log(f'  - {spec["author"]} [{spec["lang"]}]: {spec["wikisource"]} not fetched yet')
                continue
            data = json.load(open(f, encoding='utf-8'))
            units = {}
            for it in data['items']:
                m = re.search(r'(\d+)\s*$', it['page'])
                if m:
                    units[(0, int(m.group(1)))] = it['lines']
            attach(spec, units, f'Tr. R. M. Gummere (1917–25), Wikisource')
            continue
        cands = catalog_ids_any(spec['by'], spec['words'], spec['lang'], spec.get('n', 2))
        if not cands:
            log(f'  - {spec["author"]} [{spec["lang"]}]: no translation found in the catalog')
            continue
        merged, labels = {}, []
        for gid in cands:
            raw, via = fetch_book(gid)
            if not raw:
                continue
            head = raw[:15000].decode('utf-8', 'replace')
            tm = re.search(r'^Translator:\s*(.+)$', head, re.M)
            if spec['translator'] and spec['translator'] not in fold(head):
                continue
            tname = tm.group(1).strip() if tm else (spec['translator'].capitalize() if spec['translator'] else '')
            ttl = re.search(r'^Title:\s*(.+)$', head, re.M)
            try:
                os.makedirs('library/debug-tr', exist_ok=True)
                body = strip_gutenberg(raw)
                mid = len(body) // 3
                open(f'library/debug-tr/{gid}.txt', 'w', encoding='utf-8').write(head[:1500] + '\n\n=== START ===\n' + body[:5000] + '\n\n=== MIDDLE ===\n' + body[mid:mid + 3000])
            except Exception:  # noqa: BLE001
                pass
            spec['_title'] = ttl.group(1) if ttl else ''
            units = tr_units(spec, strip_gutenberg(raw))
            if not units:
                continue
            if spec['parser'] == 'dante':
                merged.update(units)
                labels.append(gid)
                tl = tname
                continue
            if attach(spec, units, (f'Tr. {tname}, ' if tname else '') + f'Project Gutenberg #{gid}'):
                break
        if merged:
            attach(spec, merged, (f'Tr. {tl}, ' if tl else '') + 'Project Gutenberg #' + ', #'.join(str(x) for x in labels))


def catalog_ids_any(by, words, lang, n):
    cat = catalog()
    ws = [fold(w) for w in words.split()]
    want = LANGS.get(lang, '')
    hits = []
    for gid, entry, l in cat:
        parts = entry.split(', by ')
        if len(parts) < 2 or fold(by) not in parts[-1] + ' ' + parts[0]:
            continue
        if not all(w in parts[0] for w in ws):
            continue
        if want and want not in l:
            continue
        if not want and l and 'english' not in l:
            continue
        hits.append(gid)
    return sorted(set(hits))[:n]


# ---------------------------------------------------------------- classic German translations
ROMAN = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100}
ORD_DE = ['erste', 'zweite', 'dritte', 'vierte', 'fünfte', 'sechste', 'siebente', 'achte', 'neunte', 'zehnte']
ZH = {'一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}


def roman(s):
    n, prev = 0, 0
    for c in reversed(s.upper()):
        v = ROMAN.get(c, 0)
        n, prev = (n - v, prev) if v < prev else (n + v, v)
    return n


def zh_num(s):
    s = s.strip('第章')
    if s == '十':
        return 10
    if '十' in s:
        a, b = s.split('十')
        return (ZH.get(a, 1) if a else 1) * 10 + (ZH.get(b, 0) if b else 0)
    return ZH.get(s, 0)


def orig_keys(author):
    """Original passages of an author by a key the German translation can be matched on."""
    out = {}
    for it in ITEMS.get(author, []):
        t = it['t']
        k = None
        if author == 'Laozi':
            k = zh_num(t) or None
        elif author == 'William Shakespeare':
            m = re.match(r'Sonnet (\d+)', t)
            k = int(m.group(1)) if m else None
        elif author == 'Dante Alighieri':
            m = re.match(r'(Inferno|Purgatorio|Paradiso), Canto ([IVXLC]+)$', t)
            k = (m.group(1), roman(m.group(2))) if m else None
        elif author in ('Horace', 'Marcus Aurelius'):
            m = re.match(r'([IVX]+|\d+)\.(\d+)$', t)
            k = ((roman(m.group(1)) if not m.group(1).isdigit() else int(m.group(1))), int(m.group(2))) if m else None
        elif author in ('Virgil', 'Epictetus'):
            m = re.search(r'(\d+)$', t)
            k = int(m.group(1)) if m else None
        if k is not None and it['l'] != 'de':
            out[k] = it
    return out


def pgde_units(key, data):
    ch = data['chapters']
    units = {}
    body = lambda x: [l for l in x if not l.startswith('§ ')]
    if key in ('laozi-wilhelm', 'shakespeare-sonette-tieck'):
        for c in ch:
            if re.fullmatch(r'\d+', c['h']):
                units[int(c['h'])] = body(c['x'])
    elif key == 'dante-streckfuss':
        cantos = [c for c in ch if any(re.match(r'§ \S+ Gesang', l) for l in c['x'][:3])]
        if len(cantos) == 100:
            for i, c in enumerate(cantos):
                k = ('Inferno', i + 1) if i < 34 else ('Purgatorio', i - 33) if i < 67 else ('Paradiso', i - 66)
                units[k] = body(c['x'])
    elif key == 'horaz-oden-voss':
        book, last = 0, 99
        for c in ch:
            m = re.match(r'(\d+)\.', c['h'])
            if not m:
                continue
            n = int(m.group(1))
            if n <= last:
                book += 1
            last = n
            units[(book, n)] = body(c['x'])
    elif key == 'vergil-idyllen-voss':
        for c in ch:
            m = re.match(r'(\w+) Idylle', c['h'])
            if m and m.group(1).lower() in ORD_DE:
                units[ORD_DE.index(m.group(1).lower()) + 1] = body(c['x'])
    elif key == 'epiktet-hilty':
        cur = None
        for l in ch[0]['x'] if ch else []:
            m = re.fullmatch(r'§ (\d+)', l)
            if m:
                cur = int(m.group(1))
                units[cur] = []
            elif cur:
                units[cur].append(l)
    for k in list(units):
        x = units[k]
        if key in ('vergil-idyllen-voss', 'horaz-oden-voss', 'dante-streckfuss'):
            # verse translations: a line of 140 characters or more is the editor's introduction, not the poem
            y = []
            for l in x:
                if len(l) >= 140 or (not l and y and not y[-1]):
                    continue
                y.append(l)
            x = units[k] = y
        while x and not x[0]:
            x.pop(0)
        while x and not x[-1]:
            x.pop()
        if not x:
            del units[k]
    return units


def schneider_units(raw):
    """Marc Aurel, Selbstbetrachtungen (F. C. Schneider): '<Erstes> Buch', then paragraphs numbered on their own line."""
    text = strip_gutenberg(raw)
    books = ['erstes', 'zweites', 'drittes', 'viertes', 'fünftes', 'sechstes', 'siebentes', 'achtes', 'neuntes', 'zehntes', 'elftes', 'zwölftes']
    units, b, n, cur = {}, 0, None, []
    def flush():
        if b and n:
            paras, buf = [], []
            for l in cur:
                if l.strip():
                    buf.append(l.strip())
                elif buf:
                    paras += [' '.join(buf), '']
                    buf = []
            if buf:
                paras.append(' '.join(buf))
            while paras and not paras[-1]:
                paras.pop()
            if paras:
                units[(b, n)] = paras
    for l in text.split('\n'):
        s = l.strip()
        m = re.fullmatch(r'(\w+) Buch\.?', s)
        if m and m.group(1).lower() in books:
            flush()
            b, n, cur = books.index(m.group(1).lower()) + 1, None, []
            continue
        if b and re.fullmatch(r'\d{1,3}\.?', s):
            flush()
            n, cur = int(s.rstrip('.')), []
            continue
        if n:
            cur.append(l)
    flush()
    return units


def attach_de(author, units, label):
    origs = orig_keys(author)
    pairs = [(origs[k], units[k]) for k in origs if k in units]
    if len(pairs) < max(3, 0.3 * len(origs)):
        log(f'    {author} [de] {label}: only {len(pairs)} of {len(origs)} matched, not used')
        return
    ratios = sorted(len(' '.join(t)) / max(1, len(' '.join(it['x']))) for it, t in pairs)
    med = ratios[len(ratios) // 2]
    good = [(it, t) for it, t in pairs if med / 2.2 <= len(' '.join(t)) / max(1, len(' '.join(it['x']))) <= med * 2.2]
    if len(good) / len(pairs) < 0.82:
        log(f'    {author} [de] {label}: lengths disagree ({len(good) / len(pairs):.0%} consistent), not used')
        return
    for it, t in good:              # a pair whose length is far off is left out rather than shown wrong
        it['tr'] = [x for x in it.get('tr', []) if x['l'] != 'de'] + [{'l': 'de', 'n': label, 'x': t}]
    log(f'  + {author} [de] {label}: {len(good)} of {len(origs)} passages ({len(good) / len(pairs):.0%} consistent)')


PGDE = [('Laozi', 'laozi-wilhelm'), ('William Shakespeare', 'shakespeare-sonette-tieck'), ('Dante Alighieri', 'dante-streckfuss'),
        ('Horace', 'horaz-oden-voss'), ('Virgil', 'vergil-idyllen-voss'), ('Epictetus', 'epiktet-hilty')]


def german_translations():
    for author, key in PGDE:
        f = os.path.join('sources/pgde', key + '.json')
        if not os.path.exists(f):
            log(f'  - {author} [de]: {key} not fetched yet')
            continue
        data = json.load(open(f, encoding='utf-8'))
        attach_de(author, pgde_units(key, data), f'Übers. {data["translator"]}, Projekt Gutenberg-DE')
    raw, via = fetch_book(15028)
    if raw:
        attach_de('Marcus Aurelius', schneider_units(raw), 'Übers. F. C. Schneider (1857), Project Gutenberg #15028')


# ---------------------------------------------------------------- write
def main():
    os.makedirs(OUT, exist_ok=True)
    log('== Perseus')
    perseus()
    log('== PoetryDB')
    poetrydb()
    log('== Wikisource (de, it, fr)')
    wikisource({'de', 'it', 'fr'})
    log('== Project Gutenberg')
    gutenberg()
    log('== Wittgenstein')
    tractatus()
    log('== Wikisource (en)')
    wikisource({'en'})
    log('== Translations')
    translations()
    log('== German translations')
    german_translations()
    # English translations stand in only while too little of the original is in the library
    for who, orig, name in (('Albert Einstein', 'de', 'German'), ('Henri Bergson', 'fr', 'French')):
        its = ITEMS.get(who, [])
        if sum(1 for x in its if x['l'] == orig) >= 100:
            ITEMS[who] = [x for x in its if x['l'] == orig]
        else:
            for x in its:
                if x['l'] == 'en':
                    x['w'] = (x['w'] + f' (English translation; the {name} original is not in the library yet)').strip()
                    x['k'] = 'Translation'
    log('== Tidy')
    tidy(ITEMS, DROPPED, log)
    shards, total = [], 0
    for f in os.listdir(OUT):
        if f.endswith('.json') and f != 'index.json':
            os.remove(os.path.join(OUT, f))
    for author in sorted(ITEMS, key=lambda a: fold(a.split()[-1])):
        items = ITEMS[author]
        for it in items:
            it.pop('_k', None)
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
    with open(os.path.join(OUT, 'dropped.txt'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(DROPPED) + '\n')


if __name__ == '__main__':
    main()
