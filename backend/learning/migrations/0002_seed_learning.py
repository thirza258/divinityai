"""Seed starter vocabulary, learning paths and reviewed quizzes.

Content is foundational and deliberately conservative. Grammar and hadith
terminology lessons describe standard definitions, while every religious
knowledge quiz answer carries a reference and is marked reviewed. The seed
is idempotent so deployments can run it without duplicating rows.
"""

from django.db import migrations

DECKS = {
    'Quran Vocabulary Starter': {
        'language': 'ar-en',
        'description': 'Twenty high-frequency Quranic words with a short verse example.',
        'items': [
            ('كتاب', 'kitāb', 'book', '', 'كتب', 'ذلك الكتاب', 'That is the Book', 'quran:2:2'),
            ('رحمة', 'raḥmah', 'mercy', '', 'رحم', 'ورحمتي وسعت كل شيء', 'My mercy encompasses all things', 'quran:7:156'),
            ('صبر', 'ṣabr', 'patience, steadfastness', '', 'صبر', 'واستعينوا بالصبر والصلاة', 'Seek help through patience and prayer', 'quran:2:153'),
            ('إيمان', 'īmān', 'faith, belief', '', 'أمن', 'آمن الرسول', 'The Messenger has believed', 'quran:2:285'),
            ('علم', 'ʿilm', 'knowledge', '', 'علم', 'العليم الحكيم', 'the All-Knowing, the Wise', 'quran:2:32'),
            ('هدى', 'hudā', 'guidance', '', 'هدي', 'هدى للمتقين', 'guidance for the God-conscious', 'quran:2:2'),
            ('نور', 'nūr', 'light', '', 'نور', 'الله نور السماوات والأرض', 'Allah is the Light of the heavens and the earth', 'quran:24:35'),
            ('قلب', 'qalb', 'heart', '', 'قلب', 'تطمئن القلوب', 'hearts find rest', 'quran:13:28'),
            ('سمع', 'samʿ', 'hearing', '', 'سمع', 'ختم الله على قلوبهم وعلى سمعهم', 'Allah has sealed their hearts and their hearing', 'quran:2:7'),
            ('بصر', 'baṣar', 'sight', '', 'بصر', 'وعلى أبصارهم غشاوة', 'and over their eyes is a veil', 'quran:2:7'),
            ('شكر', 'shukr', 'gratitude', '', 'شكر', 'واشكروا لي', 'and be grateful to Me', 'quran:2:152'),
            ('ذكر', 'dhikr', 'remembrance', '', 'ذكر', 'فاذكروني أذكركم', 'So remember Me; I will remember you', 'quran:2:152'),
            ('خير', 'khayr', 'good, better', '', 'خير', 'وأن تصوموا خير لكم', 'and that you fast is better for you', 'quran:2:184'),
            ('حق', 'ḥaqq', 'truth, right', '', 'حقق', 'ولا تلبسوا الحق بالباطل', 'Do not mix truth with falsehood', 'quran:2:42'),
            ('عدل', 'ʿadl', 'justice, fairness', '', 'عدل', 'اعدلوا هو أقرب للتقوى', 'Be just; that is nearer to righteousness', 'quran:5:8'),
            ('سلام', 'salām', 'peace', '', 'سلم', 'سلام عليكم بما صبرتم', 'Peace be upon you for what you patiently endured', 'quran:13:24'),
            ('حكم', 'ḥikmah', 'wisdom', '', 'حكم', 'وكان الله عزيزاً حكيماً', 'and Allah is ever All-Mighty, All-Wise', 'quran:4:56'),
            ('رشد', 'rushd', 'right guidance, maturity', '', 'رشد', 'قد تبين الرشد من الغي', 'the right course has become clear from error', 'quran:2:256'),
            ('جهد', 'juhd', 'effort, striving', '', 'جهد', 'وجاهدوا في الله حق جهاده', 'Strive in the cause of Allah as it deserves', 'quran:22:78'),
            ('نفع', 'nafʿ', 'benefit, usefulness', '', 'نفع', 'ما لا يملك لكم ضراً ولا نفعاً', 'what can neither harm nor benefit you', 'quran:5:76'),
        ],
    },
    'Kosakata Quran — Indonesia': {
        'language': 'ar-id',
        'description': 'Delapan kata Quran yang sering muncul, dengan contoh ayat singkat.',
        'items': [
            ('كتاب', 'kitāb', 'book', 'buku', 'كتب', 'ذلك الكتاب', 'Itulah Kitab', 'quran:2:2'),
            ('رحمة', 'raḥmah', 'mercy', 'rahmat', 'رحم', 'ورحمتي وسعت كل شيء', 'Rahmat-Ku meliputi segala sesuatu', 'quran:7:156'),
            ('صبر', 'ṣabr', 'patience', 'kesabaran', 'صبر', 'واستعينوا بالصبر والصلاة', 'Mintalah pertolongan dengan sabar dan salat', 'quran:2:153'),
            ('علم', 'ʿilm', 'knowledge', 'ilmu', 'علم', 'العليم الحكيم', 'Yang Maha Mengetahui, Maha Bijaksana', 'quran:2:32'),
            ('نور', 'nūr', 'light', 'cahaya', 'نور', 'الله نور السماوات والأرض', 'Allah adalah cahaya langit dan bumi', 'quran:24:35'),
            ('قلب', 'qalb', 'heart', 'hati', 'قلب', 'تطمئن القلوب', 'hati menjadi tenang', 'quran:13:28'),
            ('سلام', 'salām', 'peace', 'kedamaian', 'سلم', 'سلام عليكم بما صبرتم', 'Salam sejahtera atasmu karena kesabaranmu', 'quran:13:24'),
            ('شكر', 'shukr', 'gratitude', 'syukur', 'شكر', 'واشكروا لي', 'dan bersyukurlah kepada-Ku', 'quran:2:152'),
        ],
    },
}


PATHS = [
    {
        'slug': 'quran-reading-basics',
        'title': 'Quran Reading Basics',
        'description': 'Letters, vowels and a first short surah. A gentle start for readers new to Arabic script.',
        'level': 'beginner',
        'category': 'quran',
        'order': 1,
        'source_note': 'Arabic script basics are language facts; Quranic quotations are referenced to the published Quran text.',
        'lessons': [
            {
                'title': 'Letters and short vowels',
                'estimated_minutes': 10,
                'references': [],
                'content_md': (
                    '## Letters and short vowels\n\n'
                    'Arabic is written and read from right to left. The core alphabet has 28 letters. '
                    'Letters change shape slightly depending on whether they join the letter before or after them.\n\n'
                    'Short vowels are written as marks above or below a letter:\n\n'
                    '- fatha ( َ ) gives an "a" sound: بَ = ba\n'
                    '- kasra ( ِ ) gives an "i" sound: بِ = bi\n'
                    '- damma ( ُ ) gives an "u" sound: بُ = bu\n'
                    '- sukun ( ْ ) marks a letter with no vowel after it\n\n'
                    'Practice reading each letter with the three short vowels. Do not rush: accuracy first, speed later.'
                ),
            },
            {
                'title': 'Joining letters and reading a verse',
                'estimated_minutes': 12,
                'references': ['quran:1:1'],
                'content_md': (
                    '## Joining letters\n\n'
                    'Most Arabic letters join to the next letter, so a word is one connected shape with small gaps. '
                    'Reading starts at the rightmost letter. Try to recognise each letter inside the joined word before '
                    'sounding the whole word.\n\n'
                    '## A first verse\n\n'
                    'بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ\n\n'
                    'Quran 1:1 — "In the name of Allah, the Entirely Merciful, the Especially Merciful."\n\n'
                    'Read it slowly, letter by letter, then join the words. The translation is a meaning, not a replacement '
                    'for the Arabic text.'
                ),
            },
            {
                'title': 'Short surah practice: Al-Ikhlas',
                'estimated_minutes': 15,
                'references': ['quran:112:1', 'quran:112:2', 'quran:112:3', 'quran:112:4'],
                'content_md': (
                    '## Surah Al-Ikhlas (112)\n\n'
                    '1. قُلْ هُوَ اللَّهُ أَحَدٌ\n\n'
                    '2. اللَّهُ الصَّمَدُ\n\n'
                    '3. لَمْ يَلِدْ وَلَمْ يُولَدْ\n\n'
                    '4. وَلَمْ يَكُن لَّهُ كُفُوًا أَحَدٌ\n\n'
                    'Translation: "Say, He is Allah, the One. Allah, the Eternal Refuge. He neither begets nor is born, '
                    'nor is there to Him any equivalent."\n\n'
                    'Practice one verse at a time. Read with a teacher or a reliable recitation recording where possible; '
                    'this lesson is a reading aid, not a recitation certification.'
                ),
            },
        ],
        'quiz': {
            'title': 'Quran Reading Check',
            'description': 'A short check on Arabic reading basics.',
            'questions': [
                {
                    'prompt': 'How many letters are in the core Arabic alphabet?',
                    'choices': ['24', '26', '28', '30'],
                    'correct_index': 2,
                    'explanation': 'The core Arabic alphabet has 28 letters.',
                    'references': ['Standard Arabic alphabet reference'],
                },
                {
                    'prompt': 'In which direction is Arabic read?',
                    'choices': ['Left to right', 'Right to left', 'Top to bottom', 'Either direction'],
                    'correct_index': 1,
                    'explanation': 'Arabic is written and read from right to left.',
                    'references': ['Standard Arabic script reference'],
                },
                {
                    'prompt': 'Surah Al-Ikhlas is which number in the Quran?',
                    'choices': ['1', '18', '112', '114'],
                    'correct_index': 2,
                    'explanation': 'Al-Ikhlas is Surah 112.',
                    'references': ['quran:112:1'],
                },
            ],
        },
    },
    {
        'slug': 'quran-vocabulary',
        'title': 'Quran Vocabulary',
        'description': 'Learn roots and high-frequency words so Quranic sentences become easier to recognise.',
        'level': 'beginner',
        'category': 'quran',
        'order': 2,
        'source_note': 'Vocabulary glosses are educational aids. Quranic wording is shown as published in the corpus.',
        'lessons': [
            {
                'title': 'Roots and word families',
                'estimated_minutes': 10,
                'references': ['quran:2:2'],
                'content_md': (
                    '## Roots and word families\n\n'
                    'Many Arabic words are built from a three-letter root. The root carries a core meaning, '
                    'while prefixes, suffixes and vowel patterns create related words.\n\n'
                    'Example: root ك-ت-ب (k-t-b) is associated with writing:\n\n'
                    '- كَتَبَ — he wrote\n'
                    '- كِتَاب — book\n'
                    '- مَكْتُوب — written\n\n'
                    'Quran 2:2 begins: ذلك الكتاب — "That is the Book." Recognising the root helps you see the family '
                    'of words around it. Computational root tools are aids; context and grammar determine the precise meaning.'
                ),
            },
            {
                'title': 'Words that repeat across the Quran',
                'estimated_minutes': 12,
                'references': ['quran:1:2', 'quran:1:4', 'quran:2:8'],
                'content_md': (
                    '## High-frequency words\n\n'
                    'Recognising a small set of frequent words makes reading much easier:\n\n'
                    '- الله — Allah, the name of God\n'
                    '- رَبّ — Lord, nurturer, sustainer (Quran 1:2: رب العالمين)\n'
                    '- يَوْم — day (Quran 1:4: يوم الدين)\n'
                    '- النَّاس — the people, humankind\n'
                    '- آمَنُوا — they believed (from the root أ-م-ن)\n\n'
                    'Read the words inside their verses and notice the short vowels. Use the starter vocabulary deck '
                    'to review them with spaced repetition.'
                ),
            },
        ],
        'quiz': {
            'title': 'Quran Vocabulary Check',
            'description': 'Check your recognition of a few foundational words.',
            'questions': [
                {
                    'prompt': 'What is the three-letter root of كتاب (book)?',
                    'choices': ['ك ت ب', 'ك ت م', 'ق ت ب', 'ك ر ب'],
                    'correct_index': 0,
                    'explanation': 'كتاب belongs to the root ك-ت-ب.',
                    'references': ['quran:2:2'],
                },
                {
                    'prompt': 'What does رَبّ (rabb) mean in Quranic usage?',
                    'choices': ['Servant', 'Lord, sustainer', 'Book', 'Day'],
                    'correct_index': 1,
                    'explanation': 'Rabb is commonly rendered as Lord, nurturer or sustainer.',
                    'references': ['quran:1:2'],
                },
                {
                    'prompt': 'What does يَوْم الدِّين (yawm al-din) refer to in Quran 1:4?',
                    'choices': ['The day of trade', 'The Day of Judgment', 'A day of travel', 'The day of creation'],
                    'correct_index': 1,
                    'explanation': 'The phrase is commonly translated as the Day of Judgment or the Day of Recompense.',
                    'references': ['quran:1:4'],
                },
            ],
        },
    },
    {
        'slug': 'arabic-fundamentals',
        'title': 'Arabic Fundamentals',
        'description': 'Nouns, verbs and particles, definiteness, gender and a first nominal sentence.',
        'level': 'beginner',
        'category': 'arabic',
        'order': 3,
        'source_note': 'Grammar statements follow standard Arabic grammar (نحو); examples are illustrative.',
        'lessons': [
            {
                'title': 'The three word types',
                'estimated_minutes': 12,
                'references': ['quran:2:2'],
                'content_md': (
                    '## The three word types\n\n'
                    'Arabic grammar traditionally groups words into three classes:\n\n'
                    '- اِسْم (ism): a noun or name — كتاب (book), الله (Allah)\n'
                    '- فِعْل (fiʿl): a verb — كتب (he wrote), يقرأ (he reads)\n'
                    '- حَرْف (ḥarf): a particle with a grammatical function — في (in), مِن (from), وَ (and)\n\n'
                    'Classify a word by how it behaves in a sentence, not only by its shape. Some forms can be ambiguous '
                    'without context, which is why grammar needs the full sentence.'
                ),
            },
            {
                'title': 'Definiteness and gender',
                'estimated_minutes': 12,
                'references': [],
                'content_md': (
                    '## Definiteness\n\n'
                    'The prefix ال (al-) usually makes a noun definite: كتاب (a book) → الكتاب (the book).\n\n'
                    '## Gender\n\n'
                    'Nouns are grammatically masculine or feminine. Many feminine nouns end in ة (ta marbuta), for example '
                    'مدرسة (school). This ending is a strong indicator but not the only one; some feminine nouns do not '
                    'carry it, and not every ة noun is feminine.\n\n'
                    'Adjectives normally agree with the noun in definiteness, gender, number and case.'
                ),
            },
            {
                'title': 'A nominal sentence',
                'estimated_minutes': 10,
                'references': ['quran:112:1'],
                'content_md': (
                    '## Nominal sentences\n\n'
                    'A nominal sentence (جملة اسمية) begins with a noun. Its two core parts are:\n\n'
                    '- مُبْتَدَأ (subject/topic): the thing being talked about\n'
                    '- خَبَر (predicate): what is said about it\n\n'
                    'Quran 112:1: اللَّهُ أَحَدٌ — "Allah is One."\n\n'
                    '- الله is the subject\n'
                    '- أحد is the predicate\n\n'
                    'Arabic often omits the present-tense "is"; the sentence is still complete.'
                ),
            },
        ],
        'quiz': {
            'title': 'Arabic Fundamentals Check',
            'description': 'A short check on word types and sentence structure.',
            'questions': [
                {
                    'prompt': 'Which word is a particle (حرف)?',
                    'choices': ['كتاب', 'في', 'كتب', 'مدرسة'],
                    'correct_index': 1,
                    'explanation': 'في (in) is a particle. كتاب and مدرسة are nouns; كتب is a verb.',
                    'references': ['Standard Arabic grammar reference'],
                },
                {
                    'prompt': 'What does the prefix ال (al-) usually indicate?',
                    'choices': ['Plural', 'Past tense', 'Definiteness', 'Feminine gender'],
                    'correct_index': 2,
                    'explanation': 'ال is the definite article.',
                    'references': ['Standard Arabic grammar reference'],
                },
                {
                    'prompt': 'In اللَّهُ أَحَدٌ (Quran 112:1), which word is the predicate (خبر)?',
                    'choices': ['الله', 'أحد', 'Both', 'Neither'],
                    'correct_index': 1,
                    'explanation': 'الله is the subject and أحد is the predicate.',
                    'references': ['quran:112:1'],
                },
            ],
        },
    },
    {
        'slug': 'nahwu-basics',
        'title': 'Nahwu Basics',
        'description': 'Sentence types, grammatical roles and the idea of iʿrab, explained carefully.',
        'level': 'beginner',
        'category': 'nahwu',
        'order': 4,
        'source_note': 'Standard nahwu definitions. Full iʿrab requires context and scholarly study; automated analysis is not a ruling.',
        'lessons': [
            {
                'title': 'Nominal and verbal sentences',
                'estimated_minutes': 12,
                'references': ['quran:1:2', 'quran:96:1'],
                'content_md': (
                    '## Two sentence patterns\n\n'
                    '- جملة اسمية (nominal): starts with a noun. Quran 1:2: الْحَمْدُ لِلَّهِ — "All praise is for Allah."\n'
                    '- جملة فعلية (verbal): starts with a verb. Quran 96:1: اقْرَأْ بِاسْمِ رَبِّكَ — "Read in the name of your Lord."\n\n'
                    'The first word is a strong clue, but a full analysis also considers what follows. A verb-first sentence '
                    'normally has an expressed or implied subject (فاعل) and may have an object (مفعول به).'
                ),
            },
            {
                'title': 'Case and iʿrab — an introduction',
                'estimated_minutes': 14,
                'references': [],
                'content_md': (
                    '## What is iʿrab?\n\n'
                    'Iʿrab (إعراب) describes how the ending of a word changes with its grammatical role. In simplified '
                    'terms:\n\n'
                    '- nominative (رفع) often ends in ـُ / ـٌ: كتابٌ\n'
                    '- accusative (نصب) often ends in ـَ / ـً: كتاباً\n'
                    '- genitive (جر) often ends in ـِ / ـٍ: كتابٍ\n\n'
                    'These endings are indicators, not a complete analysis: duals, plurals, diptotes and invariable words '
                    'behave differently. Do not assign iʿrab from a word alone; read the whole sentence and consult '
                    'a teacher for difficult cases.'
                ),
            },
        ],
        'quiz': {
            'title': 'Nahwu Basics Check',
            'description': 'Check sentence-type and case-ending basics.',
            'questions': [
                {
                    'prompt': 'Which sentence is verbal (جملة فعلية)?',
                    'choices': ['الْحَمْدُ لِلَّهِ', 'اقْرَأْ بِاسْمِ رَبِّكَ', 'اللَّهُ أَحَدٌ', 'ذَلِكَ الْكِتَابُ'],
                    'correct_index': 1,
                    'explanation': 'It begins with the verb اقرأ.',
                    'references': ['quran:96:1'],
                },
                {
                    'prompt': 'Which ending commonly marks the nominative (رفع)?',
                    'choices': ['ـَ', 'ـِ', 'ـُ', 'ـْ'],
                    'correct_index': 2,
                    'explanation': 'A damma (ـُ) commonly marks the nominative for singular nouns.',
                    'references': ['Standard nahwu reference'],
                },
            ],
        },
    },
    {
        'slug': 'sarf-basics',
        'title': 'Sarf Basics',
        'description': 'Verb forms, roots, verbal nouns and participles — the building blocks of Arabic morphology.',
        'level': 'beginner',
        'category': 'sarf',
        'order': 5,
        'source_note': 'Standard morphology (صرف) patterns. Meanings of forms vary by verb and context.',
        'lessons': [
            {
                'title': 'Verb forms from a root',
                'estimated_minutes': 14,
                'references': [],
                'content_md': (
                    '## The ten common verb forms\n\n'
                    'Arabic morphology describes verb patterns using the model root ف-ع-ل. Common forms include:\n\n'
                    '- I: فَعَلَ\n'
                    '- II: فَعَّلَ\n'
                    '- III: فَاعَلَ\n'
                    '- IV: أَفْعَلَ\n'
                    '- V: تَفَعَّلَ\n'
                    '- VI: تَفَاعَلَ\n'
                    '- VII: اِنْفَعَلَ\n'
                    '- VIII: اِفْتَعَلَ\n'
                    '- IX: اِفْعَلَّ\n'
                    '- X: اِسْتَفْعَلَ\n\n'
                    'The forms often add shades such as intensification, seeking, reciprocity or reflexivity, but the exact '
                    'meaning depends on the verb and its context. Learn forms through real examples rather than assuming '
                    'one fixed translation.'
                ),
            },
            {
                'title': 'Verbal nouns and participles',
                'estimated_minutes': 12,
                'references': [],
                'content_md': (
                    '## Verbal nouns (مصدر)\n\n'
                    'A verbal noun names the action: كَتَبَ (he wrote) → كِتَابَة (writing). Masdar patterns vary by verb form.\n\n'
                    '## Participles\n\n'
                    '- Active participle (اسم فاعل): the doer — كَاتِب (writer)\n'
                    '- Passive participle (اسم مفعول): the one acted upon — مَكْتُوب (written)\n\n'
                    'These are patterns, not automatic translations. A participle can function as a noun or adjective in '
                    'context, and a word may have more than one plausible analysis.'
                ),
            },
        ],
        'quiz': {
            'title': 'Sarf Basics Check',
            'description': 'Check recognition of common morphology patterns.',
            'questions': [
                {
                    'prompt': 'Which form is اِسْتَغْفَرَ?',
                    'choices': ['Form II', 'Form VIII', 'Form X', 'Form I'],
                    'correct_index': 2,
                    'explanation': 'استغفر follows the استفعل pattern, traditionally counted as Form X.',
                    'references': ['Standard sarf reference'],
                },
                {
                    'prompt': 'What is the verbal noun (مصدر) of كَتَبَ?',
                    'choices': ['كَاتِب', 'مَكْتُوب', 'كِتَابَة', 'يَكْتُب'],
                    'correct_index': 2,
                    'explanation': 'كتابة is the verbal noun; كاتب is an active participle and مكتوب a passive participle.',
                    'references': ['Standard sarf reference'],
                },
            ],
        },
    },
    {
        'slug': 'hadith-terminology',
        'title': 'Hadith Terminology',
        'description': 'How reports are structured and graded — and why the platform never infers authenticity.',
        'level': 'beginner',
        'category': 'hadith',
        'order': 6,
        'source_note': 'Definitions follow the hadith sciences (مصطلح الحديث). Grading is always attributed to a named authority and edition.',
        'lessons': [
            {
                'title': 'Isnad and matn',
                'estimated_minutes': 10,
                'references': [],
                'content_md': (
                    '## Two parts of a report\n\n'
                    'A hadith report is commonly described in two parts:\n\n'
                    '- إِسْنَاد (isnad): the chain of narrators through whom the report was transmitted\n'
                    '- مَتْن (matn): the text of the report itself\n\n'
                    'Hadith scholars study both the chain and the text. A strong chain does not by itself prove the '
                    'meaning is correctly understood, and a report can be graded differently by different scholars or '
                    'editions.\n\n'
                    'This platform shows the grading exactly as its source states it, with the grading authority. If no '
                    'grading is present, the platform does not infer one.'
                ),
            },
            {
                'title': 'Sahih, hasan and daʿif',
                'estimated_minutes': 12,
                'references': ['quran:59:7'],
                'content_md': (
                    '## Common grading terms\n\n'
                    '- صَحِيح (sahih): generally accepted as authentic under the criteria applied by the grading scholar\n'
                    '- حَسَن (hasan): generally acceptable, often with a slightly weaker chain\n'
                    '- ضَعِيف (daʿif): weak under the criteria applied\n\n'
                    'These are technical judgments, not simple labels a reader can assign alone. Scholars may differ, and '
                    'a grading is tied to a particular work, edition and methodology. Never present an inferred grade as '
                    'if a scholar had stated it.\n\n'
                    'The Quran directs believers to take what the Messenger gives and refrain from what he forbids '
                    '(Quran 59:7). How individual reports are authenticated is the work of specialists.'
                ),
            },
        ],
        'quiz': {
            'title': 'Hadith Terminology Check',
            'description': 'Check the core terms and the platform’s transparency rule.',
            'questions': [
                {
                    'prompt': 'What is the chain of narrators in a hadith called?',
                    'choices': ['Matn', 'Isnad', 'Tafsir', 'Masdar'],
                    'correct_index': 1,
                    'explanation': 'The chain of transmission is the isnad; the text is the matn.',
                    'references': ['Standard hadith terminology reference'],
                },
                {
                    'prompt': 'What should the platform do when a hadith has no grading metadata?',
                    'choices': ['Infer sahih from its wording', 'Label it hasan by default', 'Leave the grade unknown and say so', 'Hide the hadith'],
                    'correct_index': 2,
                    'explanation': 'Authenticity is never inferred. Missing grading metadata is shown as unknown.',
                    'references': ['DivinityAI source-governance rule', 'quran:59:7'],
                },
            ],
        },
    },
    {
        'slug': 'islamic-knowledge-basics',
        'title': 'Islamic Knowledge Basics',
        'description': 'Primary sources, scholarly responsibility and the adab of seeking knowledge.',
        'level': 'beginner',
        'category': 'islamic-studies',
        'order': 7,
        'source_note': 'Introductory material only. The platform does not issue fatwas; consult qualified scholars for personal rulings.',
        'lessons': [
            {
                'title': 'Primary sources of guidance',
                'estimated_minutes': 12,
                'references': ['quran:4:59', 'quran:59:7'],
                'content_md': (
                    '## Quran and Sunnah\n\n'
                    'The Quran is the primary revealed text of Islam. The Sunnah — the Prophet’s teachings, actions and '
                    'approvals as transmitted in hadith — is the second primary textual source for understanding the religion.\n\n'
                    'Quran 4:59 instructs believers to obey Allah and obey the Messenger and those in authority among them, '
                    'and to refer disputes back to Allah and the Messenger. Quran 59:7 speaks of taking what the Messenger '
                    'gives and refraining from what he forbids.\n\n'
                    'Scholars use additional tools such as consensus, analogy and the objectives of the law, but the details '
                    'and rankings of these tools vary among schools. This platform presents evidence and documented '
                    'positions; it does not replace trained scholarship.'
                ),
            },
            {
                'title': 'Adab of seeking knowledge',
                'estimated_minutes': 10,
                'references': ['quran:20:114', 'quran:17:36'],
                'content_md': (
                    '## Sincerity and verification\n\n'
                    'Quran 20:114 includes the supplication: رَبِّ زِدْنِي عِلْمًا — "My Lord, increase me in knowledge."\n\n'
                    'Quran 17:36 warns: وَلَا تَقْفُ مَا لَيْسَ لَكَ بِهِ عِلْمٌ — "Do not pursue that of which you have no '
                    'knowledge."\n\n'
                    'Practical adab for research:\n\n'
                    '- Verify references against the original source.\n'
                    '- Distinguish a primary text from a scholar’s interpretation.\n'
                    '- Represent disagreement fairly and avoid claiming consensus without evidence.\n'
                    '- Ask a qualified teacher or scholar about personal rulings.\n'
                    '- Treat AI output as a research aid, never as a religious authority.'
                ),
            },
        ],
        'quiz': {
            'title': 'Islamic Knowledge Basics Check',
            'description': 'Check the source hierarchy and the right response to insufficient evidence.',
            'questions': [
                {
                    'prompt': 'Which two are the primary textual sources in Islamic knowledge?',
                    'choices': ['Quran and Sunnah', 'Tafsir and dictionary', 'Poetry and history', 'Consensus and analogy alone'],
                    'correct_index': 0,
                    'explanation': 'The Quran and the Sunnah are the primary textual sources; other tools are used by scholars to interpret them.',
                    'references': ['quran:4:59', 'quran:59:7'],
                },
                {
                    'prompt': 'What should you do if an AI answer has insufficient evidence for a religious ruling?',
                    'choices': ['Treat the answer as a fatwa', 'Ask it to guess', 'Consult a qualified scholar and do not treat the AI as authoritative', 'Assume the majority view'],
                    'correct_index': 2,
                    'explanation': 'DivinityAI is an educational aid, not a mufti. Insufficient evidence must be acknowledged and a qualified scholar consulted.',
                    'references': ['DivinityAI scope policy', 'quran:17:36'],
                },
                {
                    'prompt': 'Which verse contains the supplication "My Lord, increase me in knowledge"?',
                    'choices': ['Quran 20:114', 'Quran 1:1', 'Quran 112:1', 'Quran 59:7'],
                    'correct_index': 0,
                    'explanation': 'Quran 20:114 contains رَبِّ زِدْنِي عِلْمًا.',
                    'references': ['quran:20:114'],
                },
            ],
        },
    },
]


def seed(apps, schema_editor):
    Deck = apps.get_model('learning', 'VocabularyDeck')
    Item = apps.get_model('learning', 'VocabularyItem')
    Path = apps.get_model('learning', 'LearningPath')
    Lesson = apps.get_model('learning', 'Lesson')
    Quiz = apps.get_model('learning', 'Quiz')
    Question = apps.get_model('learning', 'QuizQuestion')

    for deck_name, config in DECKS.items():
        deck, _ = Deck.objects.get_or_create(
            user=None, name=deck_name,
            defaults={
                'description': config['description'], 'language': config['language'],
                'is_starter': True,
            },
        )
        for arabic, transliteration, en, indonesian, root, example_ar, example_translation, reference in config['items']:
            Item.objects.get_or_create(
                deck=deck, arabic=arabic,
                defaults={
                    'transliteration': transliteration,
                    'translation_en': en,
                    'translation_id': indonesian,
                    'root': root,
                    'example_ar': example_ar,
                    'example_translation': example_translation,
                    'attribution': (
                        'Starter vocabulary gloss by DivinityAI. Quranic example is referenced to the '
                        'published Quran dataset; read the canonical verse for full context.'
                    ),
                },
            )

    for config in PATHS:
        path, _ = Path.objects.get_or_create(
            slug=config['slug'],
            defaults={
                'title': config['title'], 'description': config['description'],
                'level': config['level'], 'category': config['category'],
                'order': config['order'], 'published': True,
                'source_note': config['source_note'],
            },
        )
        for order, lesson in enumerate(config['lessons'], 1):
            Lesson.objects.get_or_create(
                path=path, order=order,
                defaults={
                    'title': lesson['title'], 'content_md': lesson['content_md'],
                    'references': lesson['references'],
                    'estimated_minutes': lesson['estimated_minutes'],
                },
            )
        quiz_config = config['quiz']
        quiz, _ = Quiz.objects.get_or_create(
            slug=f"{config['slug']}-check",
            defaults={
                'path': path, 'title': quiz_config['title'],
                'description': quiz_config['description'], 'passing_score': 70,
            },
        )
        for order, question in enumerate(quiz_config['questions'], 1):
            Question.objects.get_or_create(
                quiz=quiz, order=order,
                defaults={
                    'prompt': question['prompt'], 'choices': question['choices'],
                    'correct_index': question['correct_index'],
                    'explanation': question['explanation'],
                    'references': question['references'],
                    'review_status': 'reviewed',
                },
            )


def unseed(apps, schema_editor):
    Deck = apps.get_model('learning', 'VocabularyDeck')
    Path = apps.get_model('learning', 'LearningPath')
    Quiz = apps.get_model('learning', 'Quiz')
    Deck.objects.filter(user=None, is_starter=True, name__in=list(DECKS)).delete()
    Quiz.objects.filter(slug__in=[f"{config['slug']}-check" for config in PATHS]).delete()
    Path.objects.filter(slug__in=[config['slug'] for config in PATHS]).delete()


class Migration(migrations.Migration):
    dependencies = [('learning', '0001_initial')]
    operations = [migrations.RunPython(seed, unseed)]