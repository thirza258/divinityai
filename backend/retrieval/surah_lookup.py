"""Detect an explicit surah reference in a query.

Detection is deliberately conservative: a name is only accepted when it
follows a surah/chapter keyword (for example "Surah Al-Fatihah"), or when the
query contains an explicit Quran reference ("Quran 2:153").  This prevents
common words and proper names such as "Muhammad" or "Al-Hajj" from forcing a
surah filter when the user is asking about something else.

A detected surah is used to retrieve and promote that surah's verses; it is a
retrieval hint, never evidence by itself.
"""

import re
from dataclasses import dataclass

from corpus.arabic_utils import fold_for_search

# number: (transliteration, Arabic name, common alternative spellings/meanings)
SURAHS = {
    1: ('Al-Fatihah', 'الفاتحة', ('fatiha', 'the opening')),
    2: ('Al-Baqarah', 'البقرة', ('baqara', 'the cow')),
    3: ('Ali Imran', 'آل عمران', ('al imran', 'ali imran', 'family of imran')),
    4: ('An-Nisa', 'النساء', ('nisa', 'the women')),
    5: ("Al-Ma'idah", 'المائدة', ('maidah', 'the table')),
    6: ("Al-An'am", 'الأنعام', ('anam', 'the cattle')),
    7: ("Al-A'raf", 'الأعراف', ('araf', 'the heights')),
    8: ('Al-Anfal', 'الأنفال', ('anfal', 'the spoils')),
    9: ('At-Tawbah', 'التوبة', ('tawba', 'tawbah', 'repentance')),
    10: ('Yunus', 'يونس', ('jonah',)),
    11: ('Hud', 'هود', ()),
    12: ('Yusuf', 'يوسف', ('joseph',)),
    13: ("Ar-Ra'd", 'الرعد', ('rad', 'thunder')),
    14: ('Ibrahim', 'إبراهيم', ('abraham',)),
    15: ('Al-Hijr', 'الحجر', ('hijr',)),
    16: ('An-Nahl', 'النحل', ('nahl', 'the bees')),
    17: ('Al-Isra', 'الإسراء', ('isra', 'bani israel', 'night journey')),
    18: ('Al-Kahf', 'الكهف', ('kahf', 'the cave')),
    19: ('Maryam', 'مريم', ('mary',)),
    20: ('Ta-Ha', 'طه', ('taha', 'ta ha')),
    21: ('Al-Anbya', 'الأنبياء', ('anbiya', 'the prophets')),
    22: ('Al-Hajj', 'الحج', ('hajj', 'pilgrimage')),
    23: ('Al-Muminun', 'المؤمنون', ('muminun', 'the believers')),
    24: ('An-Nur', 'النور', ('nur', 'the light')),
    25: ('Al-Furqan', 'الفرقان', ('furqan', 'the criterion')),
    26: ("Ash-Shu'ara", 'الشعراء', ('shuara', 'the poets')),
    27: ('An-Naml', 'النمل', ('naml', 'the ants')),
    28: ('Al-Qasas', 'القصص', ('qasas', 'the stories')),
    29: ('Al-Ankabut', 'العنكبوت', ('ankabut', 'the spider')),
    30: ('Ar-Rum', 'الروم', ('rum', 'the romans')),
    31: ('Luqman', 'لقمان', ()),
    32: ('As-Sajdah', 'السجدة', ('sajdah', 'prostration')),
    33: ('Al-Ahzab', 'الأحزاب', ('ahzab', 'the confederates')),
    34: ('Saba', 'سبأ', ('sheba',)),
    35: ('Fatir', 'فاطر', ('the originator',)),
    36: ('Ya-Sin', 'يس', ('yasin', 'yaseen', 'ya sin')),
    37: ('As-Saffat', 'الصافات', ('saffat',)),
    38: ('Sad', 'ص', ()),
    39: ('Az-Zumar', 'الزمر', ('zumar', 'the crowds')),
    40: ('Ghafir', 'غافر', ('the forgiver',)),
    41: ('Fussilat', 'فصلت', ('explained',)),
    42: ('Ash-Shuraa', 'الشورى', ('shura', 'consultation')),
    43: ('Az-Zukhruf', 'الزخرف', ('zukhruf', 'gold ornaments')),
    44: ('Ad-Dukhan', 'الدخان', ('dukhan', 'smoke')),
    45: ('Al-Jathiyah', 'الجاثية', ('jathiyah', 'kneeling')),
    46: ('Al-Ahqaf', 'الأحقاف', ('ahqaf', 'the dunes')),
    47: ('Muhammad', 'محمد', ()),
    48: ('Al-Fath', 'الفتح', ('fath', 'victory')),
    49: ('Al-Hujurat', 'الحجرات', ('hujurat', 'the rooms')),
    50: ('Qaf', 'ق', ()),
    51: ('Adh-Dhariyat', 'الذاريات', ('dhariyat',)),
    52: ('At-Tur', 'الطور', ('tur', 'the mount')),
    53: ('An-Najm', 'النجم', ('najm', 'the star')),
    54: ('Al-Qamar', 'القمر', ('qamar', 'the moon')),
    55: ('Ar-Rahman', 'الرحمن', ('rahman', 'the most merciful')),
    56: ("Al-Waqi'ah", 'الواقعة', ('waqiah', 'the event')),
    57: ('Al-Hadid', 'الحديد', ('hadid', 'iron')),
    58: ('Al-Mujadila', 'المجادلة', ('mujadila', 'the disputing woman')),
    59: ('Al-Hashr', 'الحشر', ('hashr', 'the exile')),
    60: ('Al-Mumtahanah', 'الممتحنة', ('mumtahanah', 'the tested woman')),
    61: ('As-Saf', 'الصف', ('saf', 'the ranks')),
    62: ('Al-Jumuah', 'الجمعة', ('jumuah', 'friday')),
    63: ('Al-Munafiqun', 'المنافقون', ('munafiqun', 'the hypocrites')),
    64: ('At-Taghabun', 'التغابن', ('taghabun', 'mutual disillusion')),
    65: ('At-Talaq', 'الطلاق', ('talaq', 'divorce')),
    66: ('At-Tahrim', 'التحريم', ('tahrim', 'the prohibition')),
    67: ('Al-Mulk', 'الملك', ('mulk', 'sovereignty')),
    68: ('Al-Qalam', 'القلم', ('qalam', 'the pen')),
    69: ('Al-Haqqah', 'الحاقة', ('haqqah', 'the reality')),
    70: ("Al-Ma'arij", 'المعارج', ('maarij', 'the ascending ways')),
    71: ('Nuh', 'نوح', ('noah',)),
    72: ('Al-Jinn', 'الجن', ('jinn',)),
    73: ('Al-Muzzammil', 'المزمل', ('muzzammil', 'the enshrouded one')),
    74: ('Al-Muddaththir', 'المدثر', ('muddaththir', 'the cloaked one')),
    75: ('Al-Qiyamah', 'القيامة', ('qiyamah', 'the resurrection')),
    76: ('Al-Insan', 'الإنسان', ('insan', 'man')),
    77: ('Al-Mursalat', 'المرسلات', ('mursalat', 'those sent forth')),
    78: ('An-Naba', 'النبأ', ('naba', 'the news')),
    79: ("An-Nazi'at", 'النازعات', ('naziat',)),
    80: ('Abasa', 'عبس', ('he frowned',)),
    81: ('At-Takwir', 'التكوير', ('takwir', 'the folding up')),
    82: ('Al-Infitar', 'الانفطار', ('infitar', 'the splitting')),
    83: ('Al-Mutaffifin', 'المطففين', ('mutaffifin', 'the defrauding')),
    84: ('Al-Inshiqaq', 'الانشقاق', ('inshiqaq', 'the splitting')),
    85: ('Al-Buruj', 'البروج', ('buruj', 'the constellations')),
    86: ('At-Tariq', 'الطارق', ('tariq', 'the night star')),
    87: ("Al-A'la", 'الأعلى', ('ala', 'the most high')),
    88: ('Al-Ghashiyah', 'الغاشية', ('ghashiyah', 'the overwhelming')),
    89: ('Al-Fajr', 'الفجر', ('fajr', 'the dawn')),
    90: ('Al-Balad', 'البلد', ('balad', 'the city')),
    91: ('Ash-Shams', 'الشمس', ('shams', 'the sun')),
    92: ('Al-Layl', 'الليل', ('layl', 'the night')),
    93: ('Ad-Duhaa', 'الضحى', ('duha', 'the morning')),
    94: ('Ash-Sharh', 'الشرح', ('sharh', 'the relief')),
    95: ('At-Tin', 'التين', ('tin', 'the fig')),
    96: ('Al-Alaq', 'العلق', ('alaq', 'the clot')),
    97: ('Al-Qadr', 'القدر', ('qadr', 'the decree')),
    98: ('Al-Bayyinah', 'البينة', ('bayyinah', 'the clear proof')),
    99: ('Az-Zalzalah', 'الزلزلة', ('zalzalah', 'the earthquake')),
    100: ('Al-Adiyat', 'العاديات', ('adiyat',)),
    101: ('Al-Qariah', 'القارعة', ('qariah', 'the calamity')),
    102: ('At-Takathur', 'التكاثر', ('takathur', 'the rivalry')),
    103: ('Al-Asr', 'العصر', ('asr', 'the time')),
    104: ('Al-Humazah', 'الهمزة', ('humazah', 'the slanderer')),
    105: ('Al-Fil', 'الفيل', ('fil', 'the elephant')),
    106: ('Quraysh', 'قريش', ()),
    107: ("Al-Ma'un", 'الماعون', ('maun', 'the small kindness')),
    108: ('Al-Kawthar', 'الكوثر', ('kawthar', 'abundance')),
    109: ('Al-Kafirun', 'الكافرون', ('kafirun', 'the disbelievers')),
    110: ('An-Nasr', 'النصر', ('nasr', 'the victory')),
    111: ('Al-Masad', 'المسد', ('masad', 'the palm fiber')),
    112: ('Al-Ikhlas', 'الإخلاص', ('ikhlas', 'sincerity')),
    113: ('Al-Falaq', 'الفلق', ('falaq', 'the daybreak')),
    114: ('An-Nas', 'الناس', ('nas', 'mankind')),
}

KEYWORDS = ('surah', 'sura', 'surat', 'chapter', 'سوره')
_NUMERIC = re.compile(
    r'(?:surah|sura|surat|chapter|سوره)\s*(?:no\.?|number|nomor|ke-?)?\s*([0-9]{1,3})',
    re.IGNORECASE,
)
_REFERENCE = re.compile(
    r'(?:quran|qur an|q|القران|قران)\s*([0-9]{1,3})\s+[0-9]{1,3}',
    re.IGNORECASE,
)

_ARTICLE_PREFIXES = ('al ', 'an ', 'at ', 'ar ', 'as ', 'ash ', 'adh ', 'ad ', 'az ', 'ali ')


@dataclass(frozen=True)
class SurahMatch:
    number: int
    name: str
    method: str
    matched_text: str

    def as_dict(self):
        return {
            'number': self.number,
            'name': self.name,
            'method': self.method,
            'matched_text': self.matched_text,
        }


def _variants(roman: str, arabic: str, extras: tuple[str, ...]) -> set[str]:
    names = {roman, arabic, *extras}
    lowered = roman.lower()
    for prefix in _ARTICLE_PREFIXES:
        if lowered.startswith(prefix):
            names.add(roman[len(prefix):])
            break
    return {fold_for_search(name) for name in names if name}


def _match(number: int, method: str, matched_text: str) -> SurahMatch:
    roman, _arabic, _extras = SURAHS[number]
    return SurahMatch(number=number, name=roman, method=method, matched_text=matched_text)


def detect_surah(query: str | None) -> SurahMatch | None:
    """Return the explicitly referenced surah, or ``None``.

    Conservative on purpose: names need a surah/chapter keyword, and numeric
    references need a surah/chapter/Quran keyword.
    """
    if not query:
        return None
    normalized = fold_for_search(query)
    padded = f' {normalized} '

    numeric = _NUMERIC.search(normalized)
    if numeric:
        number = int(numeric.group(1))
        if 1 <= number <= 114:
            return _match(number, 'number', numeric.group(0))

    reference = _REFERENCE.search(normalized)
    if reference:
        number = int(reference.group(1))
        if 1 <= number <= 114:
            return _match(number, 'quran_reference', reference.group(0))

    for number, (roman, arabic, extras) in SURAHS.items():
        for name in _variants(roman, arabic, extras):
            for keyword in KEYWORDS:
                phrase = f'{keyword} {name}'
                if phrase in padded:
                    return _match(number, 'name', phrase)
    return None