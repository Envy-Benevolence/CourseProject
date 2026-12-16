"""Deterministic Russian text preparation for local audiobook synthesis.

The book itself is never changed. Numbers are read in nominative form by default;
chapter labels are feminine ordinals. This is not a full morphological analyzer.
"""
import re
import unicodedata

ONES = ('ноль','один','два','три','четыре','пять','шесть','семь','восемь','девять')
TEENS = ('десять','одиннадцать','двенадцать','тринадцать','четырнадцать','пятнадцать','шестнадцать','семнадцать','восемнадцать','девятнадцать')
TENS = ('','','двадцать','тридцать','сорок','пятьдесят','шестьдесят','семьдесят','восемьдесят','девяносто')
HUNDREDS = ('','сто','двести','триста','четыреста','пятьсот','шестьсот','семьсот','восемьсот','девятьсот')
SCALES = (('', '', ''), ('тысяча','тысячи','тысяч'), ('миллион','миллиона','миллионов'), ('миллиард','миллиарда','миллиардов'), ('триллион','триллиона','триллионов'), ('квадриллион','квадриллиона','квадриллионов'))
ORDINALS = {1:'первая',2:'вторая',3:'третья',4:'четвёртая',5:'пятая',6:'шестая',7:'седьмая',8:'восьмая',9:'девятая',10:'десятая',11:'одиннадцатая',12:'двенадцатая',13:'тринадцатая',14:'четырнадцатая',15:'пятнадцатая',16:'шестнадцатая',17:'семнадцатая',18:'восемнадцатая',19:'девятнадцатая',20:'двадцатая',30:'тридцатая',40:'сороковая',50:'пятидесятая',60:'шестидесятая',70:'семидесятая',80:'восьмидесятая',90:'девяностая',100:'сотая',200:'двухсотая',300:'трёхсотая',400:'четырёхсотая',500:'пятисотая',600:'шестисотая',700:'семисотая',800:'восьмисотая',900:'девятисотая',1000:'тысячная'}

def plural(n):
    return 2 if 11 <= n % 100 <= 14 else 0 if n % 10 == 1 else 1 if 2 <= n % 10 <= 4 else 2

def triplet(n, feminine=False):
    h, rem = divmod(n,100)
    words = [HUNDREDS[h]] if h else []
    if 10 <= rem < 20: words.append(TEENS[rem-10])
    else:
        t,u = divmod(rem,10)
        if t: words.append(TENS[t])
        if u: words.append(('одна' if u==1 else 'две') if feminine and u in (1,2) else ONES[u])
    return words

def cardinal(n):
    if n < 0: return 'минус ' + cardinal(-n)
    if n == 0: return ONES[0]
    if n >= 1000**len(SCALES): return ' '.join(ONES[int(c)] for c in str(n))
    groups=[]; i=0
    while n:
        n, group=divmod(n,1000)
        if group:
            words=triplet(group,i==1)
            if i: words.append(SCALES[i][plural(group)])
            groups.append(' '.join(words))
        i+=1
    return ' '.join(reversed(groups))

def ordinal_feminine(n):
    if n in ORDINALS: return ORDINALS[n]
    if 0<n<1000:
        rem=n%100
        tail=rem if rem in ORDINALS else n%10 if n%10 else rem
        if tail in ORDINALS: return cardinal(n-tail)+' '+ORDINALS[tail]
    return 'номер '+cardinal(n)

def number_words(raw):
    raw=raw.replace('−','-')
    sign=''
    if raw[0] in '+-':
        sign='плюс ' if raw[0]=='+' else 'минус '
        raw=raw[1:]
    raw=re.sub(r'[ \u00a0\u202f]','',raw)
    if re.search(r'[.,]',raw):
        a,b=re.split(r'[.,]',raw,maxsplit=1)
        return sign+number_words(a)+' '+('запятая' if ',' in raw else 'точка')+' '+' '.join(ONES[int(c)] for c in b)
    if len(raw)>18 or (len(raw)>1 and raw.startswith('0')):
        return sign+' '.join(ONES[int(c)] for c in raw)
    return sign+cardinal(int(raw))

_ROMAN=re.compile(r'M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})$')
def roman_value(s):
    if not s or not _ROMAN.fullmatch(s): return None
    values=dict(I=1,V=5,X=10,L=50,C=100,D=500,M=1000)
    return sum(-values[c] if i+1<len(s) and values[c]<values[s[i+1]] else values[c] for i,c in enumerate(s))

CHAPTER=re.compile(r'\b(глава)\s+(\d{1,4}|[IVXLCDM]{1,15})(?=\s|[.:!?—–-]|$)',re.I)
NUM=re.compile(r'(?<!\d)(?<![\w])(?:[+−-](?=\d))?\d+(?:[ \u00a0\u202f]\d{3}(?!\d))*(?:[.,]\d+)?|\d+(?:[.,]\d+)?')

def normalize(text):
    text=unicodedata.normalize('NFKC',text).replace('\r\n','\n').replace('\r','\n').replace('\u00ad','')
    text=re.sub(r'(?<=[а-яёА-ЯЁ])-\s*\n(?=[а-яё])','',text)
    text=re.sub(r'[^\S\n]+',' ',text)
    # Keep actual paragraph breaks, join visual lines of a PDF; preserve dialogue starts.
    text=re.sub(r'\n[ \t]*(?=[—–])','\n\n',text)
    text=re.sub(r'\n[ \t]*\n(?:[ \t]*\n)*','\n\n',text)
    text=re.sub(r'(?<!\n)\n(?!\n)',' ',text)
    def chapter(m):
        raw=m[2]; n=int(raw) if raw.isdecimal() else roman_value(raw.upper())
        return m[1]+' '+ordinal_feminine(n) if n else m[0]
    text=CHAPTER.sub(chapter,text)
    # Standalone Roman-number chapter headings (e.g. II. Комната).
    text=re.sub(r'(?m)(^|\n\n)([IVXLCDM]{1,15})\.(?=\s+[А-ЯЁ])',
                lambda m:m[1]+'Глава '+ordinal_feminine(roman_value(m[2]))+'.' if roman_value(m[2]) else m[0],text)
    # Expand common units without changing the source book.
    text=re.sub(r'(\d+)\s*%',lambda m:number_words(m[1])+' '+('процент','процента','процентов')[plural(int(m[1]))] if len(m[1])<=18 else m[0],text)
    text=NUM.sub(lambda m:number_words(m[0]),text)
    return text.strip()

# Abbreviations and initials should not be interpreted as sentence endings.
ABBREV=re.compile(r'(?:\b(?:г|ул|стр|рис|им|проф|доц|др|пр|см|т|е|д|п|руб|коп|кг|км|мл|мин|сек)|\b[А-ЯЁA-Z])\.$',re.I)
END=re.compile(r'(?:[.!?…]+)[»”\"’\')\]]*(?=\s|$)')

def speech_segments(text):
    """(phrase, extra silence in ms). Punctuation reaches the model unchanged."""
    result=[]
    paragraphs=[p.strip() for p in normalize(text).split('\n\n') if p.strip()]
    for index, paragraph in enumerate(paragraphs):
        paragraph=paragraph.strip()
        if not paragraph: continue
        start=0; parts=[]
        for m in END.finditer(paragraph):
            end=m.end(); phrase=paragraph[start:end].strip()
            if not phrase: continue
            if m.group().startswith('.') and m.group().count('.')==1 and ABBREV.search(phrase) and end<len(paragraph): continue
            # Closing dialogue quotes must not hide the intonation mark at the end.
            phrase=phrase.rstrip('»”\"’\')]').strip()
            pause=650 if '…' in m.group() or '...' in m.group() else 420 if '?' in m.group() or '!' in m.group() else 360
            parts.append((phrase,pause)); start=end
        tail=paragraph[start:].strip()
        if tail: parts.append((tail,160))
        if parts:
            last,pause=parts[-1]; parts[-1]=(last,max(pause,620) if index<len(paragraphs)-1 else pause)
        for phrase,pause in parts:
            # Bound model input, especially after number expansion; split at word boundaries.
            while len(phrase)>350:
                i=phrase.rfind(' ',0,350)
                if i<1: i=350
                result.append((phrase[:i].strip(),120)); phrase=phrase[i:].strip()
            if phrase: result.append((phrase,pause))
    return result


# Russian voice can read Latin-script names approximately. This is transliteration,
# not an English-language pronunciation model. Spell upper-case abbreviations.
_LATIN = dict(zip('abcdefghijklmnopqrstuvwxyz', ('а','б','к','д','е','ф','г','х','и','дж','к','л','м','н','о','п','к','р','с','т','у','в','в','кс','й','з')))
_LETTERS = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ', ('эй','би','си','ди','и','эф','джи','эйч','ай','джей','кей','эл','эм','эн','оу','пи','кью','ар','эс','ти','ю','ви','дабл ю','икс','уай','зет')))
_DIGRAPHS = {'sh':'ш','ch':'ч','th':'т','ph':'ф','qu':'кв','zh':'ж','sch':'щ','oo':'у','ee':'и','ck':'к','ng':'нг','ya':'я','yu':'ю','yo':'ё','kh':'х','ts':'ц','ou':'ау','ai':'эй','ay':'эй'}
_SYMBOLS = {'@':' собака ', '№':' номер ', '&':' и ', '+':' плюс ', '=':' равно ', '€':' евро ', '$':' долларов ', '₽':' рублей ', '£':' фунтов ', '×':' умножить на ', '÷':' разделить на ', '°':' градусов ', '≤':' меньше или равно ', '≥':' больше или равно ', '→':' далее ', '/':' дробь '}

def model_text(text):
    for symbol, replacement in _SYMBOLS.items():
        # + also marks stress in Silero; preserve explicit user-supplied stress in words.
        if symbol == '+':
            text=re.sub(r'(?<![а-яёА-ЯЁ])\+|\+(?![а-яёА-ЯЁ])',replacement,text)
        else:
            text=text.replace(symbol,replacement)
    def latin(m):
        word=m[0]
        if word.isupper() and len(word)<=8:
            return ' '.join(_LETTERS[c] for c in word)
        low=word.lower(); parts=[]; i=0
        while i<len(low):
            match=next((k for k in (low[i:i+3],low[i:i+2]) if k in _DIGRAPHS),None)
            if match: parts.append(_DIGRAPHS[match]);i+=len(match)
            else: parts.append(_LATIN[low[i]]);i+=1
        out=''.join(parts)
        return out.capitalize() if word[0].isupper() else out
    # Remove accents from Latin letters only, retaining Russian ё/й.
    text=''.join(''.join(x for x in unicodedata.normalize('NFD',c) if not unicodedata.combining(x)) if 'LATIN' in unicodedata.name(c,'') else c for c in text)
    text=re.sub(r'[A-Za-z]+',latin,text)
    # Other alphabets are not within the supported pronunciation model.
    if any(c.isalpha() and not ('а'<=c.lower()<='я' or c.lower()=='ё') for c in text):
        raise ValueError('В тексте есть неподдерживаемый алфавит. Для него нужна отдельная языковая модель.')
    return re.sub(r'[^\S\n]+',' ',text).strip()
