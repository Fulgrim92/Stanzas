"""Last pass over the library before it is written: removes what feels out of place in a feed of passages.

- editorial apparatus inside poems (variant readings such as "sure. Ed: sure; 1635-69]", transcriber's notes)
- tables of contents and index pages
- prose cut off in the middle: a passage that starts mid-sentence is joined to the one before it;
  where the cut was a formula the source did not carry (the text before ends with ":"), both go
- formula-heavy technical passages (relativity papers and the like)
- TeX markup in the Tractatus becomes readable symbols
- passages that lean on the text before them ("But", "Thus", "In the preceding chapter") are marked d=1:
  the app shows them less often in the feed and opens them with the passage before as context
"""
import re

PROSE_KINDS = {'Passage', 'Translation', 'Section', 'Chapter', 'Kapitel', 'Abschnitt', 'Essai', 'Rede', 'Epistula',
               'Ὑπόμνημα', 'Satz', 'Aphorismus', 'Maxime'}
RUNNING = {'Passage', 'Translation', 'Section', 'Chapter', 'Kapitel', 'Abschnitt', 'Essai', 'Rede', 'Epistula', 'Ὑπόμνημα'}

APPARATUS = re.compile(r'(\bEd:\s|\s(1[5-7]\d\d)(-\d\d)?\]\s*$|^\s*\S[^\]]{0,70}\][^\]]{0,40}\b1[5-7]\d\d\]\s*$|transcriber\W*s note|see facsimile)', re.I)
NOT_AUTHOR = re.compile(r'\b(probably by|attributed to|wrongly ascribed|not by donne)\b', re.I)
TOC = re.compile(r'^(inhalt|contents|table des matières|index|register|inhaltsverzeichnis)\b[:.]?', re.I)

OPENERS = {
    'en': r'(but|and|thus|hence|so|this|these|that|those|such|it|here|there|therefore|accordingly|moreover|furthermore|however|nor|yet|again|now|similarly|finally|consequently|in this|in the (preceding|previous|last|present)|as (we|i) have (seen|said)|the (former|latter)|for this reason)\b',
    'de': r'(aber|und|denn|daher|also|dies|diese|dieser|dieses|doch|dagegen|darum|somit|ferner|hier|nun|deshalb|demnach|jedoch|indessen|freilich|ebenso|wie (wir|ich) (gesehen|gesagt))\b',
    'fr': r'(mais|et|ainsi|donc|cela|ceci|ce|cette|ces|or|aussi|pourtant|cependant|enfin|de là|par là|comme (nous|je) l\'?avons)\b',
    'it': r'(ma|e|così|dunque|questo|questa|perciò|però|quindi)\b',
}
BACKREF = re.compile(r'\b(preceding chapter|previous chapter|last chapter|as we have seen|we have seen|above-mentioned|the foregoing|vorigen kapitel|wie oben|oben gesagt|chapitre précédent|ci-dessus)\b', re.I)

GREEK = dict(alpha='α', beta='β', gamma='γ', delta='δ', epsilon='ε', zeta='ζ', eta='η', theta='θ', iota='ι', kappa='κ', lambda_='λ',
             mu='μ', nu='ν', xi='ξ', pi='π', rho='ρ', sigma='σ', tau='τ', phi='φ', chi='χ', psi='ψ', omega='ω',
             Gamma='Γ', Delta='Δ', Theta='Θ', Lambda='Λ', Xi='Ξ', Pi='Π', Sigma='Σ', Phi='Φ', Psi='Ψ', Omega='Ω')
SYM = dict(sum='Σ', prod='Π', vdash='⊢', prime='′', times='×', cdot='·', ldots='…', dots='…', cdots='⋯', lnot='~', neg='~',
           supset='⊃', subset='⊂', equiv='≡', ne='≠', neq='≠', le='≤', ge='≥', infty='∞', vee='∨', wedge='∧', cdotp='·', to='→',
           rightarrow='→', quad=' ', qquad='  ')
SYM.update({' ': ' ', ',': ' ', ';': ' ', '!': ''})
SUP = str.maketrans('0123456789+-=()nνiκμ′', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿᵛⁱᵏᵘ′')
SUPCH = set('0123456789+-=()nνiκμ′')
SUBCH = set('0123456789+-=()aeoxnνκ')
SUB = str.maketrans('0123456789+-=()aeoxnνκ', '₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₙᵥₖ')


def tex(s):
    s = s.replace('\\displaystyle', '')
    for _ in range(4):
        s = re.sub(r'\\text\{([^{}]*)\}', r'\1', s)
        s = re.sub(r'\\binom\{([^{}]*)\}\{([^{}]*)\}', r'C(\1, \2)', s)
        s = re.sub(r'\\bar\{([^{}]*)\}', lambda m: m.group(1) + '\u0304', s)
        s = re.sub(r'\\overline\{([^{}]*)\}', lambda m: m.group(1) + '\u0304', s)
    s = re.sub(r'\\([A-Za-z]+|[ ,;!])', lambda m: GREEK.get(m.group(1), GREEK.get(m.group(1) + '_', SYM.get(m.group(1), m.group(1)))), s)

    def script(m, table, mark):
        body = m.group(1) if m.group(1) is not None else m.group(2)
        t = body.translate(table)
        ok = all(c in (SUPCH if table is SUP else SUBCH) for c in body)
        return t if ok else mark + body
    for _ in range(3):
        s = re.sub(r'\^\{([^{}]*)\}|\^(\S)', lambda m: script(m, SUP, '^'), s)
        s = re.sub(r'_\{([^{}]*)\}|_(\S)', lambda m: script(m, SUB, '_'), s)
        s = re.sub(r'\{([^{}]*)\}', r'\1', s)
    return re.sub(r'\s{2,}', ' ', s).strip()


def detex(line):
    return re.sub(r'\[math\](.*?)\[/math\]', lambda m: tex(m.group(1)), line)


def technical(text):
    w = text.split()
    n = max(1, len(w))
    single = sum(1 for x in w if re.fullmatch(r"[(\[]?[A-Za-zα-ωΑ-Ω][)\],.;:]?", x)
                 and x.strip('(),.;:[]') not in ('a', 'A', 'I', 'à', 'y', 'o', 'O', 'e', 'é', 'i', 'u'))
    sym = len(re.findall(r'[=+<>∫∑√∂′″±×÷^_|]|\d+\s*[/·]\s*\d+', text))
    return (single + sym * 2) / n


def plain(it):
    return ' '.join(l.strip() for l in it['x'] if l.strip())


def latin(lang):
    return lang not in ('grc', 'el', 'zh', 'ja', 'he', 'ar')


def tidy(ITEMS, DROPPED, log):
    stats = {}

    def drop(it, why):
        stats[why] = stats.get(why, 0) + 1
        DROPPED.append(f'{it["a"]} | {it["w"]} | {it["t"][:50]} | {why} | {plain(it)[:60]}')

    for author, items in ITEMS.items():
        out = []
        for it in items:
            prose = it['k'] in PROSE_KINDS
            lines = [detex(l) for l in it['x']]
            if not prose:
                kept = [l for l in lines if not APPARATUS.search(l)]
                if len(kept) != len(lines):
                    stats['apparatus lines removed'] = stats.get('apparatus lines removed', 0) + len(lines) - len(kept)
                lines = kept
                while lines and not lines[-1].strip():
                    lines.pop()
            else:
                if lines and re.match(r'^\s*[-–—]\s+\S', lines[0]):
                    lines[0] = re.sub(r'^\s*[-–—]\s+', '', lines[0])
            it['x'] = lines
            t = plain(it)
            if len(t) < 12:
                drop(it, 'empty after cleaning')
                continue
            if TOC.match(t) or len(re.findall(r'=[^=\s][^=]{0,60}=', t)) >= 4 or re.search(r'(\.\s?){6,}\s*\d+', t):
                drop(it, 'table of contents or index')
                continue
            # a chapter heading that picked up the end of the section before ("FOOTNOTES:: CHAPTER II", "]: CHAPTER IV")
            it['t'] = re.sub(r'^\s*(?:(?:foot)?notes?\s*:+\s*|\]\s*:+\s*)+(?=\S)', '', it['t'], flags=re.I) or it['t']
            if re.match(r'^\s*(foot)?notes?\W*(·\s*\d+)?\s*$|^\s*anmerkungen\W*(·\s*\d+)?\s*$', it['t'], re.I):
                drop(it, 'footnotes')
                continue
            if len(re.findall(r'\b\d{1,4}(?:\s*(?:note|n\.|f\.|ff\.))?\s*[,;.]', t)) >= 3 and len(re.findall(r'\b\d{1,4}\b', t)) * 9 > len(t.split()):
                drop(it, 'table of contents or index')
                continue
            if not prose and NOT_AUTHOR.search(t[:160]):
                drop(it, 'editorial note: not by the author')
                continue
            if it['k'] in RUNNING and latin(it['l']):
                if re.match(r'^\*\)|^(proof|beweis)\b', t, re.I):
                    drop(it, 'footnote or proof')
                    continue
                if len(t) > 160 and technical(t) >= 0.1:
                    drop(it, 'technical: formulas')
                    continue
                prev = out[-1] if out else None
                same = prev is not None and prev['w'] == it['w'] and prev['k'] == it['k'] and prev['l'] == it['l']
                if same and re.match(r'^[a-zäöüàâçéèêëîïôûù]', t) and not re.match(r'^[a-z]\)', t):
                    if plain(prev).rstrip().endswith(':'):
                        out.pop()
                        drop(prev, 'formula missing from the source')
                        drop(it, 'formula missing from the source')
                        continue
                    if 'tr' not in prev and 'tr' not in it and len(plain(prev)) + len(t) < 4000:
                        prev['x'] = prev['x'] + [''] + it['x']
                        stats['joined to the passage before'] = stats.get('joined to the passage before', 0) + 1
                        continue
                    it['d'] = 1
                op = OPENERS.get(it['l'])
                if (op and re.match(op, t, re.I)) or BACKREF.search(t[:300]):
                    it['d'] = 1
                    stats['marked as needing context'] = stats.get('marked as needing context', 0) + 1
            out.append(it)
        ITEMS[author] = out
    log('  tidy: ' + ', '.join(f'{v} {k}' for k, v in sorted(stats.items())))
    return stats
