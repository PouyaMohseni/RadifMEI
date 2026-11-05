"""Lessons of the Radif MEI primer. Every snippet here is checked by build_tutorial.py:
correct examples must validate against MEI 5.1 and pass radif_check.py with no error;
each mistake must make radif_check.py report an error, which the page then quotes.

Snippet fields:
  layer     events inside <layer> (notes, with <artic> children)
  controls  control events inside <measure>, after </staff>
  staffdef  content of <staffDef> (e.g. a key signature)
  scoredef  content of <scoreDef> before <staffGrp> (e.g. a symbolTable)
  instrument  staff label used for ⊥ (default tar)
  head      content of <meiHead> after <encodingDesc> (workList, manifestationList)
  head_hidden  header content needed for the check but not shown (e.g. the work a relation points to)
  mdivs     content of <body>; each <score>…</score> stands for the lesson's score
  facsimile content of <music> before <body>
  section_pre  content of <section> before the measure (e.g. <pb/>)
  show      what to display instead, when only part of a long document matters; it must occur in it
  formal_label  label of the formal line (default "grammar"; "model" for the edition lessons)
  score_post  content of <score> after the music (e.g. the poem printed apart)
  vocab_add list of (parent xml:id, categories): declarations added to the file's <classDecls>,
            inside that taxonomy or category ("classDecls" for a taxonomy of your own)
Highlights: {{n|text}} marks text n in the code; notes[n-1] explains it.
"""

CHAPTERS = [
    ("start", "Three ideas"),
    ("acc", "Accidentals"),
    ("st", "Stroke"),
    ("cs", "Compound stroke"),
    ("tr", "Trill"),
    ("aux", "Auxiliary-note figures"),
    ("vib", "Vibrato"),
    ("perf", "Finger and string"),
    ("rep", "Repeats"),
    ("na", "Does not apply (⊥)"),
    ("ed", "Edition: from master to book"),
    ("glyph", "Edition: what its glyphs mean"),
    ("mode", "Edition: modes and pages"),
    ("lyr", "Lyrics"),
    ("vocab", "Adding to the vocabulary"),
]

# The work behind Vaziri's 1936 book, for lessons that show only its edition.
VAZIRI_1936_WORK = ('<workList><work xml:id="radif.learnings"><title>Radif: Learnings</title><expressionList>'
                     '<expression xml:id="narration-1" type="narration"><title>Oral narration by Ali Naqi Vaziri</title>'
                     '<contributor role="performer"><persName>Ali Naqi Vaziri</persName></contributor>'
                     '<perfMedium><perfResList><perfRes>tar</perfRes></perfResList></perfMedium></expression>'
                     '<expression xml:id="transcription-vaziri-1936" type="transcription"><title>Transcription by Ali Naqi Vaziri</title>'
                     '<contributor role="transcriber"><persName>Ali Naqi Vaziri</persName></contributor>'
                     '<creation><date isodate="1936">1936</date></creation>'
                     '<perfMedium><perfResList><perfRes>tar</perfRes></perfResList></perfMedium>'
                     '<classification><termList class="#radif-schools"><term class="#school.vaziri">Vaziri</term></termList></classification>'
                     '<relationList><relation rel="isTransformationOf" target="#narration-1"/></relationList>'
                     '</expression></expressionList></work></workList>')

LESSONS = [
    # ------------------------------------------------------------------ start
    dict(
        id="ideas", chapter="start", title="How every sign is encoded",
        formal="N = { T = vT : T ∈ MN }",
        rule=("Each modifier value on a note is one MEI element. Its @class holds one head token, "
              "which names the value, and any number of setting tokens, which name its parameters. "
              "A sign either sits on the note as an <artic> child, or points to the note with @startid. "
              "The tokens carry the meaning. The glyph comes later, from the school's font."),
        layer='<note xml:id="n1" pname="a" oct="4" dur="4">\n  {{1|<artic class="#st.rast"/>}}\n</note>',
        controls='<trill staff="1" {{2|startid="#n1"}} class="{{3|#tr.trill}} {{4|#tr.c.riz}}"/>',
        notes=["A sign on the note itself: an <artic> child. Strokes and compound strokes live here.",
               "A sign that points to the note. Trills, eshāreh figures, vibrato and fingering live here.",
               "The head token: this element is a trill.",
               "A setting token: this trill is played with riz (its parameter c)."],
    ),
    # ------------------------------------------------------------------ acc
    dict(
        id="acc-note", chapter="acc", title="Koron and sori on a note", persian="کرن / سری",
        dataset=["acc.koron", "acc.sori"], formal="Acc = Koron",
        rule=("MEI 5 already has koron and sori as accidental values. Use @accid on the note. "
              "No @class is needed."),
        layer='<note xml:id="n1" pname="b" oct="4" dur="4" {{1|accid="koron"}}/>\n<note xml:id="n2" pname="f" oct="5" dur="4" {{2|accid="sori"}}/>',
        notes=["Koron, written before the note.", "Sori."],
        mistake=dict(layer='<note xml:id="n1" pname="b" oct="4" dur="4">\n  <artic class="#acc.koron"/>\n</note>',
                     why="Accidentals are native MEI: do not invent an element for them."),
    ),
    dict(
        id="acc-key", chapter="acc", title="Koron in the key signature", persian="کرن در سرکلید",
        formal="(no note-level value)",
        rule=("A key signature may mix flats, korons and soris in any order. Write <keyAccid> children in "
              "the order the edition prints them. Notes then carry the sounding accidental as @accid.ges. "
              "The key signature is not a modifier of the note, so the note's record is empty."),
        staffdef='<keySig>\n  {{1|<keyAccid pname="b" oct="4" accid="f"/>}}\n  {{2|<keyAccid pname="a" oct="4" accid="koron"/>}}\n</keySig>',
        layer='<note xml:id="n1" pname="a" oct="4" dur="4" {{3|accid.ges="koron"}}/>',
        notes=["B♭ first, as printed.", "Then A koron: Shur on G.", "Sounding accidental, not written at the note."],
    ),
    # ------------------------------------------------------------------ st
    dict(
        id="st-note", chapter="st", title="Rāst, chap, no stroke", persian="مضراب راست / چپ",
        dataset=["pl.rast", "pl.chap", "pl.nostroke"], formal="St = Rast",
        rule=("A stroke is an <artic> child of the note with one head token: st.rast, st.chap or "
              "st.nostroke. The token keeps the tradition's name. On tar rāst is the downstroke, but on "
              "setar the direction is reversed, so the encoding does not say up or down. "
              "A note has at most one stroke."),
        layer=('<note xml:id="n1" pname="g" oct="4" dur="8">\n  <artic class="{{1|#st.rast}}"/>\n</note>\n'
               '<note xml:id="n2" pname="a" oct="4" dur="8">\n  <artic class="{{2|#st.chap}}"/>\n</note>\n'
               '<note xml:id="n3" pname="b" oct="4" dur="4">\n  <artic class="{{3|#st.nostroke}}"/>\n</note>'),
        notes=["Mezrāb-e rāst.", "Mezrāb-e chap.", "Bedun-e mezrāb: play without a stroke."],
        mistake=dict(layer='<note xml:id="n1" pname="g" oct="4" dur="4">\n  <artic class="#st.rast"/>\n  <artic class="#st.chap"/>\n</note>',
                     why="A note can carry only one value per type."),
        exercise=dict(q="Encode a C5 quarter note played with mezrāb-e chap.",
                      layer='<note xml:id="n1" pname="c" oct="5" dur="4">\n  <artic class="#st.chap"/>\n</note>'),
    ),
    dict(
        id="st-span", chapter="st", title="One stroke over a passage", persian="مضراب ممتد",
        dataset=["pl.chap.sustained"], formal="St = Chap (over n1…n3)",
        rule=("When an edition marks a whole passage with one stroke direction (drawn like a pedal line), "
              "use a <dir> that spans the passage with @startid and @endid."),
        layer='<note xml:id="n1" pname="g" oct="4" dur="8"/>\n<note xml:id="n2" pname="a" oct="4" dur="8"/>\n<note xml:id="n3" pname="b" oct="4" dur="4"/>',
        controls='<dir staff="1" {{1|startid="#n1" endid="#n3"}} class="#st.chap" {{2|extender="true"}}>∨</dir>',
        notes=["The passage the stroke applies to.", "The line drawn after the sign."],
    ),
    # ------------------------------------------------------------------ cs
    dict(
        id="cs-riz", chapter="cs", title="Riz: plain, short, long", persian="ریز / تک ریز",
        dataset=["cp.riz", "cp.riz.short", "cp.riz.long"], formal="CS = Riz(Short)",
        rule=("Riz is an <artic> child with the head token cs.riz. Its length l is a setting token: "
              "cs.riz.short (tak riz) or cs.riz.long (termolo legāto). Leave it out when the edition does not say."),
        layer=('<note xml:id="n1" pname="a" oct="4" dur="2">\n  <artic class="{{1|#cs.riz}}"/>\n</note>\n'
               '<note xml:id="n2" pname="a" oct="4" dur="4">\n  <artic class="#cs.riz {{2|#cs.riz.short}}"/>\n</note>'),
        notes=["Riz, length not specified: Riz(∅).", "Tak riz: Riz(Short)."],
        mistake=dict(layer='<note xml:id="n1" pname="a" oct="4" dur="4">\n  <artic class="#cs.riz.short"/>\n</note>',
                     why="A setting token never stands alone: it needs its head token."),
    ),
    dict(
        id="cs-dorrab", chapter="cs", title="Dorrāb: standard, inverted, third finger", persian="دراب",
        dataset=["cp.dorrab", "cp.dorrab.inverted", "cp.dorrab.f3"], formal="CS = Dorrab(Standard, Finger3)",
        rule=("Dorrāb (right–left–right) has two settings: v (standard or inverted) and f, the finger that "
              "plays its last note. Add cs.dorrab.inverted or cs.dorrab.f2 / cs.dorrab.f3 as needed."),
        layer=('<note xml:id="n1" pname="a" oct="4" dur="4">\n  <artic class="#cs.dorrab {{1|#cs.dorrab.f3}}"/>\n</note>\n'
               '<note xml:id="n2" pname="a" oct="4" dur="4">\n  <artic class="#cs.dorrab {{2|#cs.dorrab.inverted}}"/>\n</note>'),
        notes=["Last note with the third finger.", "Inverted dorrāb (Barkhordar 2018)."],
        mistake=dict(layer='<note xml:id="n1" pname="a" oct="4" dur="4">\n  <artic class="#cs.dorrab #cs.dorrab.f2 #cs.dorrab.f3"/>\n</note>',
                     why="Some settings exclude each other: one finger only."),
    ),
    # ------------------------------------------------------------------ tr
    dict(
        id="tr-basic", chapter="tr", title="Trill and the accidental above it", persian="تریل",
        dataset=["tr.trill"], formal="Tr = Trill(Koron, ∅, ∅)",
        rule=("A trill is a <trill> pointing to the note, with head token tr.trill. By default it goes to "
              "the next note of the scale. An accidental written above it changes that note: use @accidupper "
              "(koron, sori, f). Flat and koron together have no MEI value yet, so use the setting tr.a.koron-flat."),
        layer='<note xml:id="n1" pname="a" oct="4" dur="2"/>\n<note xml:id="n2" pname="f" oct="4" dur="2"/>',
        controls=('<trill staff="1" startid="#n1" {{1|accidupper="koron"}} class="#tr.trill"/>\n'
                  '<trill staff="1" startid="#n2" class="#tr.trill {{2|#tr.a.koron-flat}}"/>'),
        notes=["The upper note is koron.", "Flat and koron above the trill (the compound accidental)."],
    ),
    dict(
        id="tr-interval", chapter="tr", title="Trill to the 3rd or 4th", formal="Tr = Trill(Interval3, ∅, ∅)",
        rule=("A 3 or 4 above the trill means it alternates with the third or fourth note of the scale. "
              "That is the same parameter t as the accidental, so a trill has one or the other, never both."),
        layer='<note xml:id="n1" pname="g" oct="4" dur="2"/>',
        controls='<trill staff="1" startid="#n1" class="#tr.trill {{1|#tr.t.interval3}}"/>',
        notes=["Alternate with the third scale degree."],
        mistake=dict(layer='<note xml:id="n1" pname="g" oct="4" dur="2"/>',
                     controls='<trill staff="1" startid="#n1" accidupper="koron" class="#tr.trill #tr.t.interval3"/>',
                     why="t is either an accidental or an interval: the two kinds are disjoint."),
    ),
    dict(
        id="tr-string", chapter="tr", title="On one string (chārak-teri)", persian="چارک تری",
        dataset=["tr.trill.flat.single", "tr.singlestring"], formal="Tr = Trill(Flat, SingleString, ∅)",
        rule=("On the tar two strings form one course. A trill played on only one of them gets tr.k.singlestring. "
              "Vaziri's chārak-teri is a trill to the next fret (a flat above) on one string."),
        layer='<note xml:id="n1" pname="a" oct="4" dur="2"/>',
        controls='<trill staff="1" startid="#n1" {{1|accidupper="f"}} class="#tr.trill {{2|#tr.k.singlestring}}"/>',
        notes=["To the next fret: a flat above.", "On a single string."],
    ),
    dict(
        id="tr-riz", chapter="tr", title="Trill played with riz", persian="تریل همراه ریز",
        dataset=["tr.trill+riz", "tr.trill.flat.single+riz"], formal="Tr = Trill(∅, ∅, Riz(Short))",
        rule=("When the trill is executed with tremolo strokes, the riz is part of the trill: its parameter c. "
              "It goes on the <trill> as tr.c.riz (plus tr.c.riz.short or .long), not as a separate riz on the note."),
        layer='<note xml:id="n1" pname="a" oct="4" dur="2"/>',
        controls='<trill staff="1" startid="#n1" class="#tr.trill {{1|#tr.c.riz}} {{2|#tr.c.riz.short}}"/>',
        notes=["The trill's compound stroke c is a riz.", "Of short length."],
        mistake=dict(layer='<note xml:id="n1" pname="a" oct="4" dur="2"/>',
                     controls='<trill staff="1" startid="#n1" class="#tr.trill #cs.riz"/>',
                     why="cs.riz is a head token of another type. Inside the trill it is tr.c.riz."),
        exercise=dict(q="Encode Vaziri's chārak-teri with riz on an A4 half note.",
                      layer='<note xml:id="n1" pname="a" oct="4" dur="2"/>',
                      controls='<trill staff="1" startid="#n1" accidupper="f" class="#tr.trill #tr.k.singlestring #tr.c.riz"/>'),
    ),
    # ------------------------------------------------------------------ aux
    dict(
        id="aux-types", chapter="aux", title="The four eshāreh figures", persian="تکیه / اشاره",
        dataset=["aux.type1", "aux.type2", "aux.type3", "aux.type4"],
        formal="Aux = (AuxNote(Type3, ∅, ∅))",
        rule=("Types 1 and 2 (tekiyeh and eshāreh be pāyin: the main note, then its upper or lower neighbour) "
              "are <ornam>. Types 3 and 4 are <mordent>, chosen by how they are played: type 3 is "
              "main–upper–main (@form='upper'), type 4 is main–lower–main (@form='lower'). Note that the "
              "vocabulary's English glosses use the opposite convention; follow the realisation."),
        layer=('<note xml:id="n1" pname="d" oct="5" dur="4"/>\n<note xml:id="n2" pname="d" oct="5" dur="4"/>\n'
               '<note xml:id="n3" pname="d" oct="5" dur="4"/>\n<note xml:id="n4" pname="d" oct="5" dur="4"/>'),
        controls=('{{1|<ornam staff="1" startid="#n1" class="#aux.type1"/>}}\n'
                  '<ornam staff="1" startid="#n2" class="#aux.type2"/>\n'
                  '<mordent staff="1" startid="#n3" {{2|form="upper"}} class="#aux.type3"/>\n'
                  '<mordent staff="1" startid="#n4" {{3|form="lower"}} class="#aux.type4"/>'),
        notes=["Tekiyeh: <ornam>.", "Eshāreh be bālā o pāyin: main–upper–main.", "Eshāreh be pāyin o bālā: main–lower–main."],
        mistake=dict(layer='<note xml:id="n1" pname="d" oct="5" dur="4"/>',
                     controls='<mordent staff="1" startid="#n1" form="lower" class="#aux.type3"/>',
                     why="The @form must match the type's realisation."),
    ),
    dict(
        id="aux-accid", chapter="aux", title="An accidental on the auxiliary note", formal="Aux = (AuxNote(Type1, Koron, ∅))",
        rule=("An accidental written with the figure fixes its auxiliary note (parameter a). Use @accidupper "
              "when the figure uses the upper neighbour (types 1 and 3) and @accidlower for the lower one "
              "(types 2 and 4). Flat + koron is the setting aux.a.koron-flat."),
        layer='<note xml:id="n1" pname="d" oct="5" dur="4"/>\n<note xml:id="n2" pname="d" oct="5" dur="4"/>',
        controls=('<ornam staff="1" startid="#n1" {{1|accidupper="koron"}} class="#aux.type1"/>\n'
                  '<ornam staff="1" startid="#n2" {{2|accidlower="f"}} class="#aux.type2"/>'),
        notes=["Tekiyeh to a koron upper note.", "Eshāreh be pāyin to a flat lower note."],
    ),
    dict(
        id="aux-cs", chapter="aux", title="With a compound stroke", persian="تکیه با تک ریز",
        dataset=["aux.type1+cp.riz.short", "aux.type2+cp.dorrab"], formal="Aux = (AuxNote(Type1, ∅, Riz(Short)))",
        rule=("When the figure is played with a riz or dorrāb as one gesture, the stroke is the figure's "
              "parameter m. Write it on the same element as setting tokens: aux.m.riz (with .short or .long) "
              "or aux.m.dorrab. Hedayat draws tekiyeh with tak riz as one fused sign."),
        layer='<note xml:id="n1" pname="d" oct="5" dur="4"/>\n<note xml:id="n2" pname="d" oct="5" dur="4"/>',
        controls=('<ornam staff="1" startid="#n1" class="#aux.type1 {{1|#aux.m.riz #aux.m.riz.short}}"/>\n'
                  '<ornam staff="1" startid="#n2" class="#aux.type2 {{2|#aux.m.dorrab}}"/>'),
        notes=["Tekiyeh with tak riz: m = Riz(Short).", "Eshāreh be pāyin on the third note of a dorrāb: m = Dorrab."],
        exercise=dict(q="Encode a tekiyeh played with a long riz on D5.",
                      layer='<note xml:id="n1" pname="d" oct="5" dur="4"/>',
                      controls='<ornam staff="1" startid="#n1" class="#aux.type1 #aux.m.riz #aux.m.riz.long"/>'),
    ),
    dict(
        id="aux-st", chapter="aux", title="With a stroke direction", persian="تکیه با مضراب چپ",
        dataset=["aux.type1+pl.chap"], formal="St = Chap, Aux = (AuxNote(Type1, ∅, ∅))",
        rule=("A stroke is never nested inside another value. Tekiyeh with chap is two values, so two "
              "elements, even when the edition draws them as one sign (Talai writes it »·)."),
        layer='<note xml:id="n1" pname="d" oct="5" dur="4">\n  {{1|<artic class="#st.chap"/>}}\n</note>',
        controls='{{2|<ornam staff="1" startid="#n1" class="#aux.type1"/>}}',
        notes=["The stroke, on the note.", "The figure, pointing to the note."],
        mistake=dict(layer='<note xml:id="n1" pname="d" oct="5" dur="4"/>',
                     controls='<ornam staff="1" startid="#n1" class="#aux.type1 #st.chap"/>',
                     why="Two head tokens on one element: split them into two elements."),
    ),
    dict(
        id="aux-seq", chapter="aux", title="Two figures on one note", formal="Aux = (AuxNote(Type1, ∅, ∅), AuxNote(Type4, ∅, ∅))",
        rule=("Aux is the one type that may repeat on a note: it is a sequence. Encode one element per "
              "figure; their document order is the order written in the source."),
        layer='<note xml:id="n1" pname="d" oct="5" dur="2"/>',
        controls=('{{1|<ornam staff="1" startid="#n1" class="#aux.type1"/>}}\n'
                  '{{2|<mordent staff="1" startid="#n1" form="lower" class="#aux.type4"/>}}'),
        notes=["First figure.", "Second figure."],
    ),
    dict(
        id="aux-trill", chapter="aux", title="With a trill", formal="Aux = (AuxNote(Type2, ∅, Trill(Koron, ∅, Riz(Short))))",
        rule=("A figure combined with a trill nests that trill (m = Trill). The trill keeps its own <trill> "
              "element, because it has its own settings. The figure carries aux.m.trill and points to it with "
              "@corresp. The checker then counts the trill inside the figure, not as a separate Tr. This is "
              "example (b) of discussion #1794."),
        layer='<note xml:id="n1" pname="e" oct="4" dur="2"/>',
        controls=('<trill {{1|xml:id="t1"}} staff="1" startid="#n1" accidupper="koron" class="#tr.trill #tr.c.riz #tr.c.riz.short"/>\n'
                  '<ornam staff="1" startid="#n1" class="#aux.type2 {{2|#aux.m.trill}}" {{3|corresp="#t1"}}/>'),
        notes=["The trill gets an id.", "The figure is combined with a trill.", "Which trill."],
    ),
    # ------------------------------------------------------------------ vib
    dict(
        id="vib-int", chapter="vib", title="Nāleh and mālesh", persian="ناله / مالش",
        dataset=["vib.light", "vib.strong"], formal="Vib = Vibrato(∅, Strong)",
        rule=("Vibrato is an <ornam>. The head token gives the intensity i: vib.light (nāleh), vib.strong "
              "(mālesh), or vib.unspecified when the edition does not distinguish."),
        layer='<note xml:id="n1" pname="g" oct="4" dur="2"/>\n<note xml:id="n2" pname="g" oct="4" dur="2"/>',
        controls=('<ornam staff="1" startid="#n1" class="{{1|#vib.light}}"/>\n'
                  '<ornam staff="1" startid="#n2" class="{{2|#vib.strong}}"/>'),
        notes=["Nāleh.", "Mālesh."],
        mistake=dict(layer='<note xml:id="n1" pname="g" oct="4" dur="2"/>',
                     controls='<ornam staff="1" startid="#n1" class="#vib.light"/>\n<ornam staff="1" startid="#n1" class="#vib.strong"/>',
                     why="One vibrato per note."),
    ),
    dict(
        id="vib-dir", chapter="vib", title="Direction of the vibrato", persian="مالش به طرف پایین",
        dataset=["vib.strong.down", "vib.strong.onesided", "vib.up"], formal="Vib = Vibrato(Down, Strong)",
        rule="The direction d is a setting: vib.d.up, vib.d.down, vib.d.both or vib.d.onesided.",
        layer='<note xml:id="n1" pname="b" oct="4" dur="2" accid="koron"/>\n<note xml:id="n2" pname="c" oct="5" dur="2"/>',
        controls=('<ornam staff="1" startid="#n1" class="#vib.strong {{1|#vib.d.down}}"/>\n'
                  '<ornam staff="1" startid="#n2" class="{{2|#vib.unspecified}} #vib.d.up"/>'),
        notes=["Mālesh toward the lower note.", "Vibrato toward the higher pitch, intensity not given."],
        exercise=dict(q="Encode a one-sided mālesh on a koron A4.",
                      layer='<note xml:id="n1" pname="a" oct="4" dur="2" accid="koron"/>',
                      controls='<ornam staff="1" startid="#n1" class="#vib.strong #vib.d.onesided"/>'),
    ),
    # ------------------------------------------------------------------ perf
    dict(
        id="perf", chapter="perf", title="Thumb, open string, finger, string", persian="شست / دست باز",
        dataset=["perf.thumb", "perf.open", "perf.string2", "pl.chap+string5"], formal="Perf = (Thumb, ∅)",
        rule=("Finger and string are one value, Perf = (f, s), encoded with <fing> pointing to the note. Its text is "
              "what the edition prints (ش, 0, 2…), and its tokens say what it means: perf.f.* for the finger, "
              "perf.s.* for the string. This follows the fingering work in MEI discussion #1795."),
        layer='<note xml:id="n1" pname="g" oct="4" dur="4"/>\n<note xml:id="n2" pname="d" oct="5" dur="4"/>\n<note xml:id="n3" pname="g" oct="4" dur="4"/>',
        controls=('<fing staff="1" startid="#n1" class="#perf.fing {{1|#perf.f.thumb}}">{{2|ش}}</fing>\n'
                  '<fing staff="1" startid="#n2" class="#perf.fing #perf.f.0" place="below">0</fing>\n'
                  '<fing staff="1" startid="#n3" class="#perf.fing {{3|#perf.s.5}}">5</fing>'),
        notes=["Meaning: the thumb.", "As printed: the Persian letter sh (shast).", "Played on the fifth string."],
    ),
    # ------------------------------------------------------------------ rep
    dict(
        id="rep-basic", chapter="rep", title="Repeat sign after a phrase", persian="تکرار",
        dataset=["rep.repeat"], formal="Rep = Repeat(∅, ∅, ∅) over n1…n2",
        rule=("Write the phrase once and span it with a <dir> carrying rep.repeat. If the edition writes a sign "
              "in the staff after the phrase (Vaziri's %), put a <space> of type radif-repeat-sign there. "
              "That is all an encoder writes; tools/expand_repeats.py adds the rest (next lessons)."),
        layer=('<beam>\n  <note xml:id="n1" pname="g" oct="4" dur="8"/>\n  <note xml:id="n2" pname="a" oct="4" dur="8" accid.ges="koron"/>\n</beam>\n'
               '{{1|<space type="radif-repeat-sign" dur="4"/>}}'),
        controls='<dir xml:id="r1" staff="1" {{2|startid="#n1" endid="#n2"}} class="#rep.repeat"/>',
        notes=["Where the edition writes its repeat sign.", "The phrase that is repeated."],
    ),
    dict(
        id="rep-count", chapter="rep", title="A count, and repeats that move", persian="مختصر بیشتر / کمتر",
        dataset=["rep.repeat.higher", "rep.repeat.lower"], formal="Rep = Repeat(3, Higher, 1)",
        rule=("n is the total number of times the phrase sounds (rep.n.2 … rep.n.12). The <dir>'s text is what "
              "the edition prints, such as Talai's 3 above a boxed phrase. Repeat higher or lower is rep.p.higher "
              "or rep.p.lower with the distance in scale steps (rep.d.1). Each repetition moves again, so it "
              "forms a sequence."),
        layer='<beam>\n  <note xml:id="n1" pname="g" oct="4" dur="8"/>\n  <note xml:id="n2" pname="a" oct="4" dur="8" accid.ges="koron"/>\n</beam>\n<space type="radif-repeat-sign" dur="4"/>',
        controls='<dir xml:id="r1" staff="1" startid="#n1" endid="#n2" class="#rep.repeat {{1|#rep.n.3}} {{2|#rep.p.higher}} {{3|#rep.d.1}}">3</dir>',
        notes=["Three times in all.", "Each time higher (mokhtasar-e bishtar).", "By one scale step."],
        exercise=dict(q="Encode a phrase n1…n2 repeated once more, one scale step lower, with a sign after it.",
                      layer='<note xml:id="n1" pname="d" oct="5" dur="8"/>\n<note xml:id="n2" pname="c" oct="5" dur="8"/>\n<space type="radif-repeat-sign" dur="4"/>',
                      controls='<dir xml:id="r1" staff="1" startid="#n1" endid="#n2" class="#rep.repeat #rep.p.lower #rep.d.1"/>'),
    ),
    dict(
        id="rep-far", chapter="rep", title="A sign that points back", formal="Rep = Repeat(∅, ∅, ∅) over n1…n2",
        rule=("Tajvidi writes circled letters in the staff that refer to a passage written earlier. Put the "
              "<space> where the letter is and point it to the repeat with @corresp. The printed letter is the "
              "<dir>'s text. The phrase may also cross barlines."),
        layer='<note xml:id="n1" pname="d" oct="5" dur="8"/>\n<note xml:id="n2" pname="c" oct="5" dur="8"/>\n<note xml:id="n3" pname="b" oct="4" dur="4" accid.ges="f"/>\n<space type="radif-repeat-sign" {{1|corresp="#r1"}} dur="4"/>',
        controls='<dir xml:id="r1" staff="1" startid="#n1" endid="#n2" class="#rep.repeat">{{2|A}}</dir>',
        notes=["This sign belongs to repeat r1, wherever it stands.", "As printed: the letter A."],
    ),
    dict(
        id="rep-full", chapter="rep", title="What the tool writes out", formal="(shorthand + performed version)",
        rule=("tools/expand_repeats.py turns the authoring form into MEI's own shorthand mechanism: a <choice> "
              "whose <abbr> is the notation as printed and whose <expan> holds the repetitions written out. "
              "Renderers show the <abbr>. Selecting ./expan everywhere gives the performed sequence. "
              "This is the output for the first repeat lesson. Do not edit it by hand: rerun the tool."),
        generated="rep-basic",
    ),
    # ------------------------------------------------------------------ na
    dict(
        id="na", chapter="na", title="∅ and ⊥", formal="∅ = not specified, ⊥ = does not apply",
        rule=("∅ needs no markup: leave the setting token out. ⊥ is not written per note either. It follows "
              "from the instrument, so a stroke on a voice staff is an error. The checker reads the instrument "
              "from the staff label or perfRes."),
        instrument="voice",
        layer='<note xml:id="n1" pname="a" oct="4" dur="4"/>',
        controls='<ornam staff="1" startid="#n1" class="#vib.light"/>',
        notes=[],
        mistake=dict(instrument="voice", layer='<note xml:id="n1" pname="a" oct="4" dur="4">\n  <artic class="#st.rast"/>\n</note>',
                     why="Strokes do not apply to voice."),
    ),
    # ------------------------------------------------------------------ ed: the chain in <meiHead>
    dict(
        id="ed-chain", chapter="ed", title="From master to book", formal_label="model",
        formal="Radif → Narration → Transcription → Edition → copy",
        rule=("A printed radif book is the end of a chain. A master's repertoire (the Radif) is performed by one person "
              "(the Narration), written down by a transcriber (the Transcription) and published (the Edition). "
              "The MEI header has a level for each, following the same library model (FRBR) as the paper: a <work>, "
              "its <expression>s, a <manifestation> and its <item>. Each level points to the one it came from with a "
              "<relation>. The next lessons fill in each level. This is Hedāyat's 1920 setar book."),
        head=('<workList>\n'
              '  {{1|<work xml:id="radif.mirza-abdollah">}}\n'
              '    <title>Radif: Mirza Abdollah</title>\n'
              '    <expressionList>\n'
              '      {{2|<expression xml:id="narration-9" type="narration">}}\n'
              '        <title>Oral narration by Mehdi Solhi</title>\n'
              '        <contributor role="performer"><persName>Mehdi Solhi</persName></contributor>\n'
              '      </expression>\n'
              '      {{3|<expression xml:id="transcription-hedayat-1920" type="transcription">}}\n'
              '        <title>Transcription by Mehdi Qoli Hedayat</title>\n'
              '        <contributor role="transcriber"><persName>Mehdi Qoli Hedayat</persName></contributor>\n'
              '        <classification><termList class="#radif-schools"><term class="#school.hedayat">Hedayat</term></termList></classification>\n'
              '        <relationList>{{4|<relation rel="isTransformationOf" target="#narration-9"/>}}</relationList>\n'
              '      </expression>\n'
              '    </expressionList>\n'
              '  </work>\n'
              '</workList>\n'
              '<manifestationList>\n'
              '  {{5|<manifestation xml:id="ed.hedayat-1920">}}\n'
              '    <titleStmt><title>Hedayat 1920</title></titleStmt>\n'
              '    <itemList>{{6|<item xml:id="item.hedayat-1920"/>}}</itemList>\n'
              '    <relationList>{{7|<relation rel="isEmbodimentOf" target="#transcription-hedayat-1920"/>}}</relationList>\n'
              '  </manifestation>\n'
              '</manifestationList>'),
        notes=["Radif: the repertoire as attributed to a master. A <work>.",
               "Narration: one person's performance of it. An <expression> of that work.",
               "Transcription: the written version. A second <expression> of the same work.",
               "The transcription was made from that narration.",
               "Edition: the printed book. A <manifestation>.",
               "The copy you encode from: a scan or a file. An <item> of the book.",
               "The book prints that transcription."],
    ),
    dict(
        id="ed-radif", chapter="ed", title="Radif: whose repertoire it is", persian="ردیف", formal_label="model",
        formal="Radif(name, master, period, description)",
        rule=("The Radif record is the attribution: the master or tradition that the repertoire is credited to. "
              "It is a <work>. The title names the attribution, the master is the <composer>, the period goes in "
              "<creation>, and a short description goes in <notesStmt>. The narration and transcription go inside it "
              "later, in an <expressionList>."),
        head=('<workList>\n'
              '  <work xml:id="radif.mirza-abdollah">\n'
              '    {{1|<title>Radif: Mirza Abdollah</title>}}\n'
              '    {{2|<composer><persName>Mirza Abdollah</persName></composer>}}\n'
              '    {{3|<creation><date startdate="1843" enddate="1918">1843–1918</date></creation>}}\n'
              '    {{4|<notesStmt><annot>Mirza Abdollah tradition, transmitted most prominently through Nour Ali Boroumand.</annot></notesStmt>}}\n'
              '  </work>\n'
              '</workList>'),
        notes=["The attribution.", "The master the repertoire is credited to.", "The period.", "The description."],
        exercise=dict(q="The corpus groups method books that have no single master under Learnings. Encode that attribution.",
                      head=('<workList>\n'
                            '  <work xml:id="radif.learnings">\n'
                            '    <title>Radif: Learnings</title>\n'
                            '    <notesStmt><annot>Pedagogical method books rather than attributed lineage transmissions.</annot></notesStmt>\n'
                            '  </work>\n'
                            '</workList>')),
    ),
    dict(
        id="ed-narration", chapter="ed", title="Narration: who performed it", persian="روایت", formal_label="model",
        formal="Narration(narrator, origin_instrument)",
        rule=("The narrator is the person whose performance the transcriber wrote down. Often this is not the master: "
              "Hedāyat's setar transcription is attributed to Mirzā Abdollāh but narrated by Mehdi Solhi. "
              "A narration is an <expression> of the radif with type=\"narration\". The narrator is a "
              "<contributor role=\"performer\">. The instrument they played goes in <perfMedium>, since it shapes the "
              "idiom and range of what was passed on."),
        head=('<workList>\n'
              '  <work xml:id="radif.mirza-abdollah">\n'
              '    <title>Radif: Mirza Abdollah</title>\n'
              '    <expressionList>\n'
              '      <expression xml:id="narration-9" {{1|type="narration"}}>\n'
              '        <title>Oral narration by Mehdi Solhi</title>\n'
              '        {{2|<contributor role="performer"><persName>Mehdi Solhi</persName></contributor>}}\n'
              '        {{3|<perfMedium><perfResList><perfRes>setar</perfRes></perfResList></perfMedium>}}\n'
              '      </expression>\n'
              '    </expressionList>\n'
              '  </work>\n'
              '</workList>'),
        notes=["This expression is a narration.", "The narrator.", "The origin instrument."],
        mistake=dict(head=('<workList>\n'
                           '  <work xml:id="radif.mirza-abdollah">\n'
                           '    <title>Radif: Mirza Abdollah</title>\n'
                           '    <expressionList>\n'
                           '      <expression xml:id="narration-9" type="narration">\n'
                           '        <title>Oral narration by Mehdi Solhi</title>\n'
                           '        <perfMedium><perfResList><perfRes>setar</perfRes></perfResList></perfMedium>\n'
                           '      </expression>\n'
                           '    </expressionList>\n'
                           '  </work>\n'
                           '</workList>'),
                     why="The title is for readers. The narrator has to be a contributor so the chain can be followed and searched."),
    ),
    dict(
        id="ed-transcription", chapter="ed", title="Transcription: who wrote it down, in which school",
        persian="آوانگاری", formal_label="model",
        formal="Transcription(transcriber, year, instrument) ∈ Transcription school",
        rule=("A transcription is a second <expression> of the same work, with type=\"transcription\": the transcriber, "
              "the year, and the instrument it was written for. The school whose notation it follows is a "
              "<classification> term that points to radif-schools in the taxonomy. A <relation rel=\"isTransformationOf\"> "
              "points to the narration it was made from. One narration can be transcribed several times; each "
              "transcription is its own expression."),
        head=('<workList>\n'
              '  <work xml:id="radif.mirza-abdollah">\n'
              '    <title>Radif: Mirza Abdollah</title>\n'
              '    <expressionList>\n'
              '      <expression xml:id="narration-9" type="narration">\n'
              '        <title>Oral narration by Mehdi Solhi</title>\n'
              '        <contributor role="performer"><persName>Mehdi Solhi</persName></contributor>\n'
              '      </expression>\n'
              '      <expression xml:id="transcription-hedayat-1920" type="transcription">\n'
              '        <title>Transcription by Mehdi Qoli Hedayat</title>\n'
              '        {{1|<contributor role="transcriber"><persName>Mehdi Qoli Hedayat</persName></contributor>}}\n'
              '        {{2|<creation><date isodate="1920">1920</date></creation>}}\n'
              '        {{3|<perfMedium><perfResList><perfRes>setar</perfRes></perfResList></perfMedium>}}\n'
              '        <classification><termList class="#radif-schools">{{4|<term class="#school.hedayat">Hedayat</term>}}</termList></classification>\n'
              '        <relationList>{{5|<relation rel="isTransformationOf" target="#narration-9"/>}}</relationList>\n'
              '      </expression>\n'
              '    </expressionList>\n'
              '  </work>\n'
              '</workList>'),
        notes=["The transcriber.", "The year.", "The instrument it was written for.",
               "The school: a token from radif-schools.", "Made from the narration by Mehdi Solhi."],
        mistake=dict(head=('<workList>\n'
                           '  <work xml:id="radif.mirza-abdollah">\n'
                           '    <title>Radif: Mirza Abdollah</title>\n'
                           '    <expressionList>\n'
                           '      <expression xml:id="narration-9" type="narration">\n'
                           '        <title>Oral narration by Mehdi Solhi</title>\n'
                           '        <contributor role="performer"><persName>Mehdi Solhi</persName></contributor>\n'
                           '      </expression>\n'
                           '      <expression xml:id="transcription-hedayat-1920" type="transcription">\n'
                           '        <title>Transcription by Mehdi Qoli Hedayat</title>\n'
                           '        <contributor role="transcriber"><persName>Mehdi Qoli Hedayat</persName></contributor>\n'
                           '        <relationList><relation rel="isTransformationOf" target="#narration-9"/></relationList>\n'
                           '      </expression>\n'
                           '    </expressionList>\n'
                           '  </work>\n'
                           '</workList>'),
                     why="The school decides which glyphs the book uses. Without it the book cannot be compared with its school."),
        exercise=dict(q="A transcriber uses Vaziri's notation together with Hedāyat's ornament signs, as During did. How is the school recorded?",
                      show='<classification><termList class="#radif-schools"><term class="#school.vaziri">Vaziri</term><term class="#school.hedayat">Hedayat</term></termList></classification>',
                      head=('<workList><work xml:id="radif.x"><title>Radif: (attribution)</title><expressionList>'
                            '<expression xml:id="narration-x" type="narration"><title>Narration</title>'
                            '<contributor role="performer"><persName>(a narrator)</persName></contributor></expression>'
                            '<expression xml:id="transcription-x" type="transcription"><title>Transcription</title>'
                            '<contributor role="transcriber"><persName>(a transcriber)</persName></contributor>'
                            '<classification><termList class="#radif-schools"><term class="#school.vaziri">Vaziri</term><term class="#school.hedayat">Hedayat</term></termList></classification>'
                            '<relationList><relation rel="isTransformationOf" target="#narration-x"/></relationList>'
                            '</expression></expressionList></work></workList>')),
    ),
    dict(
        id="ed-edition", chapter="ed", title="Edition: the printed book and your copy", persian="چاپ", formal_label="model",
        formal="Edition(engraver, publisher, year, pages, notation_style, staff_type, digitization_method, lyric_script, annotation_language)",
        rule=("The book is a <manifestation>, linked by rel=\"isEmbodimentOf\" to the transcription it prints. The engraver "
              "is in its <titleStmt>, the publisher and year in <pubStmt>, and the page count in <physDesc>. The production "
              "attributes the corpus found significant are typed <annot>s: notation_style (handwritten or computerized), "
              "staff_type (printed or hand-drawn), lyric_script and annotation_language. The copy you actually encode from, "
              "a scan or the publisher's file, is an <item> that records its digitization_method. This is Vaziri's 1936 book."),
        head_hidden=VAZIRI_1936_WORK,
        head=('<manifestationList>\n'
              '  <manifestation xml:id="ed.vaziri-1936">\n'
              '    <titleStmt>\n'
              '      <title>Vaziri 1936</title>\n'
              '      {{1|<contributor role="engraver"><persName>Ali Naqi Vaziri</persName></contributor>}}\n'
              '    </titleStmt>\n'
              '    <pubStmt>{{2|<date isodate="1936">1936</date>}}</pubStmt>\n'
              '    <notesStmt>\n'
              '      {{3|<annot type="notation_style">handwritten</annot>}}\n'
              '      <annot type="staff_type">hand-drawn</annot>\n'
              '      <annot type="annotation_language">Persian, Italian</annot>\n'
              '    </notesStmt>\n'
              '    <itemList>\n'
              '      <item xml:id="item.vaziri-1936">{{4|<notesStmt><annot type="digitization_method">scanned</annot></notesStmt>}}</item>\n'
              '    </itemList>\n'
              '    <relationList>{{5|<relation rel="isEmbodimentOf" target="#transcription-vaziri-1936"/>}}</relationList>\n'
              '  </manifestation>\n'
              '</manifestationList>'),
        notes=["Who engraved it. Here Vaziri engraved his own transcription.",
               "Publication year. A publisher, when known, goes here too.",
               "The production attributes. lyric_script is left out because this book has no lyrics.",
               "Your copy: scanned from print.",
               "The book prints Vaziri's 1936 transcription."],
        mistake=dict(head_hidden=VAZIRI_1936_WORK, head=('<manifestationList>\n'
                                             '  <manifestation xml:id="ed.vaziri-1936">\n'
                                             '    <titleStmt><title>Vaziri 1936</title></titleStmt>\n'
                                             '    <relationList><relation rel="isEmbodimentOf" target="#narration-1"/></relationList>\n'
                                             '  </manifestation>\n'
                                             '</manifestationList>'),
                     why="A book prints a transcription. The narration is the performance behind it, one step further back."),
        exercise=dict(q=("Ebrahimi and Samadpour 1998 was computer-engraved on printed staves and published by the Mahoor "
                         "Institute of Culture and Arts, with performance notes in Italian. Your copy is a scan. Encode the edition."),
                      head_hidden=('<workList><work xml:id="radif.learnings"><title>Radif: Learnings</title><expressionList>'
                                   '<expression xml:id="narration-12" type="narration"><title>Oral narration by Saeed Hormozi</title>'
                                   '<contributor role="performer"><persName>Saeed Hormozi</persName></contributor></expression>'
                                   '<expression xml:id="transcription-ebrahimi-and-samadpour-1998" type="transcription">'
                                   '<title>Transcription by Mohammad Reza Ebrahimi and Ali Samadpour</title>'
                                   '<contributor role="transcriber"><persName>Mohammad Reza Ebrahimi</persName></contributor>'
                                   '<contributor role="transcriber"><persName>Ali Samadpour</persName></contributor>'
                                   '<classification><termList class="#radif-schools"><term class="#school.vaziri">Vaziri</term></termList></classification>'
                                   '<relationList><relation rel="isTransformationOf" target="#narration-12"/></relationList>'
                                   '</expression></expressionList></work></workList>'),
                      head=('<manifestationList>\n'
                            '  <manifestation xml:id="ed.ebrahimi-and-samadpour-1998">\n'
                            '    <titleStmt><title>Ebrahimi and Samadpour 1998</title></titleStmt>\n'
                            '    <pubStmt>\n'
                            '      <publisher>Mahoor Institute of Culture and Arts</publisher>\n'
                            '      <date isodate="1998">1998</date>\n'
                            '    </pubStmt>\n'
                            '    <notesStmt>\n'
                            '      <annot type="notation_style">computerized</annot>\n'
                            '      <annot type="staff_type">printed</annot>\n'
                            '      <annot type="annotation_language">Italian</annot>\n'
                            '    </notesStmt>\n'
                            '    <itemList>\n'
                            '      <item xml:id="item.ebrahimi-and-samadpour-1998"><notesStmt><annot type="digitization_method">scanned</annot></notesStmt></item>\n'
                            '    </itemList>\n'
                            '    <relationList><relation rel="isEmbodimentOf" target="#transcription-ebrahimi-and-samadpour-1998"/></relationList>\n'
                            '  </manifestation>\n'
                            '</manifestationList>')),
    ),
    # ------------------------------------------------------------------ glyph: what the signs mean
    dict(
        id="ed-school", chapter="glyph", title="A school's own glyphs", formal_label="model",
        formal="Transcription school(name, period) → Symbol convention(glyph, semantic_id, positional_rule, description)",
        rule=("A transcription school is a category in radif-taxonomy.xml, such as school.vaziri or school.hedayat, with its "
              "period. The school's canonical glyphs, its symbol conventions, are written once in a file of their own "
              "(examples/00-school-vaziri.mei). There, the <symbolTable> is classed with the school, and each <symbolDef> "
              "holds one glyph: its meaning in @class, the positional rule, a description and the image. If the note-level "
              "grammar has no value for a glyph, as with pushideh, the glyph gets the status outside-grammar instead of a @class."),
        scoredef=('<symbolTable xml:id="sc.vaziri" {{1|class="#school.vaziri"}}>\n'
                  '  <symbolDef xml:id="sc.vaziri.cp.riz" {{2|class="#cs.riz"}}>\n'
                  '    <symName>cp.riz</symName>\n'
                  '    {{3|<symProp><propName type="local">positional_rule</propName><propValue>above</propValue></symProp>}}\n'
                  '    <graphic target="../../osf_upload/glyphs/vaziri-1922_ds_rz.jpg" mimetype="image/jpeg"/>\n'
                  '    {{4|<annot>Riz (tremolo)</annot>}}\n'
                  '  </symbolDef>\n'
                  '  <symbolDef xml:id="sc.vaziri.x.pushideh">\n'
                  '    <symName>x.pushideh</symName>\n'
                  '    {{5|<symProp><propName type="local">status</propName><propValue>outside-grammar</propValue></symProp>}}\n'
                  '    <symProp><propName type="local">positional_rule</propName><propValue>above</propValue></symProp>\n'
                  '    <graphic target="../../osf_upload/glyphs/vaziri-1936_ds_psh.jpg" mimetype="image/jpeg"/>\n'
                  '    <annot>Pushideh (play ~4 cm further along)</annot>\n'
                  '  </symbolDef>\n'
                  '</symbolTable>'),
        notes=["These are the Vaziri school's glyphs.", "What the glyph means.", "Where it is written.",
               "What it tells the player.", "Real notation that the note-level grammar does not cover."],
        mistake=dict(scoredef=('<symbolTable xml:id="sc.vaziri" class="#school.vaziri">\n'
                               '  <symbolDef xml:id="sc.vaziri.x.pushideh">\n'
                               '    <symName>x.pushideh</symName>\n'
                               '    <graphic target="../../osf_upload/glyphs/vaziri-1936_ds_psh.jpg" mimetype="image/jpeg"/>\n'
                               '    <annot>Pushideh (play ~4 cm further along)</annot>\n'
                               '  </symbolDef>\n'
                               '</symbolTable>'),
                     why="Say that pushideh is outside the grammar. Otherwise it looks like a glyph nobody has interpreted yet."),
    ),
    dict(
        id="ed-conv", chapter="glyph", title="What a glyph means in this book", formal_label="model",
        formal="Transcription convention(glyph, semantic_id, positional_rule, preface_page, source) ⇢ derived_from",
        rule=("Each edition declares its own glyphs in a <symbolTable> in its <scoreDef>. One <symbolDef> per glyph holds "
              "the glyph as printed, its meaning in @class, the positional rule, the preface page where the book explains it, "
              "and how the meaning was established. That last property, meaning_source, is one of: preface consultation, "
              "cross-edition comparison, audio alignment, expert input. When the book uses its school's glyph, @corresp "
              "points to the school's <symbolDef>; this is the paper's derived_from link. tools/edition_header.py writes "
              "the whole table for any edition in the dataset. This is Ghafouri's 2004 riz."),
        scoredef=('<symbolTable>\n'
                  '  <symbolDef xml:id="conv.ghafouri-2004.rz" {{1|class="#cs.riz"}}\n'
                  '             {{2|corresp="00-school-vaziri.mei#sc.vaziri.cp.riz"}}>\n'
                  '    <symName>cp.riz</symName>\n'
                  '    <symProp><propName type="local">positional_rule</propName><propValue>above</propValue></symProp>\n'
                  '    {{3|<symProp><propName type="local">preface_page</propName><propValue>8</propValue></symProp>}}\n'
                  '    {{4|<symProp><propName type="local">meaning_source</propName><propValue>expert input</propValue></symProp>}}\n'
                  '    {{5|<graphic target="../../osf_upload/glyphs/ghafouri-2004_ds_rz.jpg" mimetype="image/jpeg"/>}}\n'
                  '  </symbolDef>\n'
                  '</symbolTable>'),
        notes=["What the glyph means in this book.", "derived_from: it is the Vaziri school's riz glyph.",
               "Where the preface defines it.", "How the meaning was established.", "The glyph as printed."],
        mistake=dict(scoredef=('<symbolTable>\n'
                               '  <symbolDef xml:id="conv.ghafouri-2004.rz" class="#cs.dorrab"\n'
                               '             corresp="00-school-vaziri.mei#sc.vaziri.cp.riz">\n'
                               '    <symName>cp.dorrab</symName>\n'
                               '    <graphic target="../../osf_upload/glyphs/ghafouri-2004_ds_rz.jpg" mimetype="image/jpeg"/>\n'
                               '  </symbolDef>\n'
                               '</symbolTable>'),
                     why=("derived_from means the book uses the school's glyph with the school's meaning. If a book gives the "
                          "glyph another meaning, that is its own convention: leave out @corresp.")),
    ),
    dict(
        id="ed-unresolved", chapter="glyph", title="A glyph nobody could interpret", formal_label="model",
        formal="Uncertainty(glyph, candidate_readings, reason)",
        rule=("Some books use a glyph without explaining it, and its meaning cannot be settled yet. Put it in the edition's "
              "table with the status unresolved, each candidate reading, and the reason. Give it no @class: the encoding does "
              "not guess. In the music, a sign drawn with it points to it with @altsym and carries no radif @class, so it "
              "stays out of the note's record until the question is settled."),
        scoredef=('<symbolTable>\n'
                  '  <symbolDef xml:id="unc.ebrahimi-and-samadpour-1998.unk">\n'
                  '    <symName>unresolved glyph</symName>\n'
                  '    {{1|<symProp><propName type="local">status</propName><propValue>unresolved</propValue></symProp>}}\n'
                  '    {{2|<symProp><propName type="local">candidate_reading</propName><propValue>vib.light</propValue></symProp>\n'
                  '    <symProp><propName type="local">candidate_reading</propName><propValue>tr.trill</propValue></symProp>\n'
                  '    <symProp><propName type="local">candidate_reading</propName><propValue>x.glissando</propValue></symProp>}}\n'
                  '    {{3|<symProp><propName type="local">reason</propName><propValue>Wavy line used without explanation (book 3, p. 42). In one occurrence a koron and a flat are written beneath it, a combination that elsewhere specifies the auxiliary pitch of a trill, so the sign may denote a trill rather than a vibrato or glissando.</propValue></symProp>}}\n'
                  '    <graphic target="../../osf_upload/glyphs/ebrahimi-and-samadpour-1998_A157_0.png" mimetype="image/png"/>\n'
                  '  </symbolDef>\n'
                  '</symbolTable>'),
        layer='<note xml:id="n1" pname="a" oct="4" dur="2"/>',
        controls='<ornam staff="1" startid="#n1" {{4|altsym="#unc.ebrahimi-and-samadpour-1998.unk"}}/>',
        instrument="setar",
        notes=["Not interpreted.", "What it might mean.", "Why it is uncertain.",
               "The sign in the music: the glyph is recorded, the meaning is not."],
        mistake=dict(scoredef=('<symbolTable>\n'
                               '  <symbolDef xml:id="unc.ebrahimi-and-samadpour-1998.unk" class="#vib.light">\n'
                               '    <symName>unresolved glyph</symName>\n'
                               '    <symProp><propName type="local">status</propName><propValue>unresolved</propValue></symProp>\n'
                               '    <symProp><propName type="local">candidate_reading</propName><propValue>vib.light</propValue></symProp>\n'
                               '    <symProp><propName type="local">candidate_reading</propName><propValue>tr.trill</propValue></symProp>\n'
                               '    <graphic target="../../osf_upload/glyphs/ebrahimi-and-samadpour-1998_A157_0.png" mimetype="image/png"/>\n'
                               '  </symbolDef>\n'
                               '</symbolTable>'),
                     instrument="setar",
                     why="Picking one reading hides the question. Keep the candidates until audio or other editions settle it."),
    ),
    dict(
        id="ed-altsym", chapter="glyph", title="A sign and the glyph the book used", formal_label="model",
        formal="sign ↦ Transcription convention",
        rule=("In the music, a sign keeps its meaning in @class, as in every lesson so far. @altsym adds which of the "
              "edition's glyphs drew it. A rendering can then show the book's own glyph, while a search by meaning still "
              "finds the sign. The two must agree: the glyph's @class and the sign's @class name the same value. "
              "To give an accidental its glyph, write it as an <accid> child of the note."),
        instrument="setar",
        scoredef=('<symbolTable>\n'
                  '  <symbolDef xml:id="conv.hedayat-1920.up" class="#st.chap"><symName>pl.chap</symName><!-- … --></symbolDef>\n'
                  '  <symbolDef xml:id="conv.hedayat-1920.kr" class="#acc.koron"><symName>acc.koron</symName><!-- … --></symbolDef>\n'
                  '</symbolTable>'),
        layer=('<note xml:id="n1" pname="g" oct="4" dur="4">\n'
               '  <artic class="#st.chap" {{1|altsym="#conv.hedayat-1920.up"}}/>\n'
               '</note>\n'
               '<note xml:id="n2" pname="b" oct="4" dur="4">\n'
               '  {{2|<accid accid="koron" altsym="#conv.hedayat-1920.kr"/>}}\n'
               '</note>'),
        notes=["Mezrāb-e chap, drawn with Hedāyat's glyph for it.", "Koron, drawn with Hedāyat's koron glyph."],
        mistake=dict(instrument="setar",
                     scoredef=('<symbolTable>\n'
                               '  <symbolDef xml:id="conv.hedayat-1920.up" class="#st.chap"><symName>pl.chap</symName><!-- … --></symbolDef>\n'
                               '</symbolTable>'),
                     layer=('<note xml:id="n1" pname="g" oct="4" dur="4">\n'
                            '  <artic class="#st.rast" altsym="#conv.hedayat-1920.up"/>\n'
                            '</note>'),
                     why="In Hedāyat 1920 this glyph means chap. Either the sign was misread or the wrong glyph was chosen."),
    ),
    # ------------------------------------------------------------------ mode: modes and pages
    dict(
        id="ed-modes", chapter="mode", title="Dastgāh, āvāz and gusheh", persian="دستگاه، آواز، گوشه", formal_label="model",
        formal="Modes → Dastgah | Avaz → Gusheh(id, name, name_variants)",
        rule=("A radif book is organized by mode. Each dastgāh or āvāz is an <mdiv> with @type and a @class that points to "
              "radif-modes in the taxonomy, where each āvāz sits inside its parent dastgāh. Each gusheh is an <mdiv> inside "
              "it, with its name in @label exactly as this book prints it. Books spell the same gusheh differently. To "
              "say that two books have the same gusheh, declare it as a category with one <label> per spelling, and "
              "point to it with @class (next chapter)."),
        mdivs=('<mdiv {{1|type="dastgah" class="#mode.shur"}} label="Dastgāh-e Shur">\n'
               '  <mdiv {{2|type="gusheh" label="Darāmad"}}>\n'
               '    <score>…</score>\n'
               '  </mdiv>\n'
               '  <mdiv type="gusheh" label="Salmak">\n'
               '    <score>…</score>\n'
               '  </mdiv>\n'
               '</mdiv>\n'
               '<mdiv {{3|type="avaz" class="#mode.abu-ata"}} label="Āvāz-e Abu Atā">\n'
               '  <mdiv type="gusheh" label="Darāmad">\n'
               '    <score>…</score>\n'
               '  </mdiv>\n'
               '</mdiv>'),
        notes=["A dastgāh, pointing to its mode.", "A gusheh, named as printed.", "An āvāz. The taxonomy knows it belongs to Shur."],
        mistake=dict(mdivs=('<mdiv type="dastgah" class="#mode.abu-ata">\n'
                            '  <mdiv type="gusheh" label="Darāmad">\n'
                            '    <score>…</score>\n'
                            '  </mdiv>\n'
                            '</mdiv>'),
                     why="Abu Atā is an āvāz of Shur, not a dastgāh of its own."),
        exercise=dict(q="Encode āvāz Dashti with its darāmad.",
                      mdivs=('<mdiv type="avaz" class="#mode.dashti" label="Dashti">\n'
                             '  <mdiv type="gusheh" label="Darāmad">\n'
                             '    <score>…</score>\n'
                             '  </mdiv>\n'
                             '</mdiv>')),
    ),
    dict(
        id="ed-pages", chapter="mode", title="The pages of the book", formal_label="model",
        formal="Edition(pages)",
        rule=("To encode a page, mark where it begins with <pb/>, giving the book's own page number in @n. To keep the scan "
              "next to the encoding, list the pages in a <facsimile> before the <body>: one <surface> per page, holding "
              "the scan as a <graphic>. @facs on the <pb> points to its surface. The book's total page count goes in "
              "the edition's <physDesc>."),
        facsimile=('<facsimile>\n'
                   '  <surface xml:id="p12">\n'
                   '    {{1|<graphic target="scans/p12.jpg"/>}}\n'
                   '  </surface>\n'
                   '</facsimile>'),
        section_pre='{{2|<pb n="12" facs="#p12"/>}}',
        layer='<note xml:id="n1" pname="g" oct="4" dur="4"/>',
        notes=["The scan of page 12.", "Page 12 begins here and is shown by that scan."],
    ),
]

# ------------------------------------------------------------------ lyr: lyrics (from two real pages)
LESSONS += [
    dict(
        id="lyr-syllables", chapter="lyr", title="Syllables under the notes", formal_label="model",
        formal="verse = the sung syllables, in time order",
        rule=("Lyrics are MEI's own <verse> and <syl>, one syllable per note. Say what the text is in: xml:lang=\"fa\" "
              "for Persian script, xml:lang=\"fa-Latn\" for a transliteration, with @translit naming the system. "
              "@wordpos says where the syllable sits in its word (i, m, t, or s for a whole word), and @con is the "
              "printed connector (d for a dash, u for a melisma line). This is Vaziri's Dastur-e Tār (1922), no. 259, "
              "a masnavi by Nezām Vafā, in Vaziri's own transliteration. Vaziri prints the short syllables of the "
              "meter on grace notes, so they are encoded there. Text is stored in reading order, so Persian is no "
              "problem for the file; right-to-left only matters when it is drawn."),
        layer=('<note xml:id="n1" pname="g" oct="4" dur="4">\n'
               '  <verse n="1" {{1|xml:lang="fa-Latn" translit="vaziri-1922"}}><syl wordpos="s">bi</syl></verse>\n'
               '</note>\n'
               '<beam>\n'
               '  <note xml:id="n2" pname="g" oct="4" dur="8" dots="1">\n'
               '    <verse n="1" xml:lang="fa-Latn" translit="vaziri-1922"><syl {{2|wordpos="i" con="d"}}>aq</syl></verse>\n'
               '  </note>\n'
               '  <note xml:id="n3" pname="a" oct="4" dur="16"/>\n'
               '</beam>\n'
               '<note xml:id="n4" pname="g" oct="4" dur="8" {{3|grace="unknown"}}>\n'
               '  <verse n="1" xml:lang="fa-Latn" translit="vaziri-1922"><syl wordpos="t">lo</syl></verse>\n'
               '</note>\n'
               '<beam>\n'
               '  <note xml:id="n5" pname="f" oct="4" dur="8" accid.ges="s">\n'
               '    <verse n="1" xml:lang="fa-Latn" translit="vaziri-1922"><syl wordpos="s">bi</syl></verse>\n'
               '  </note>\n'
               '  <note xml:id="n6" pname="g" oct="4" dur="8"/>\n'
               '</beam>'),
        controls='{{4|<slur staff="1" startid="#n2" endid="#n3" curvedir="below"/>}}',
        notes=["Persian in Latin letters, in Vaziri's own system.",
               "aq begins a word that lo ends; the dash is printed.",
               "The short syllable lo is sung on a grace note.",
               "aq is held over two notes."],
        mistake=dict(layer=('<note xml:id="n1" pname="g" oct="4" dur="4">\n'
                            '  <verse n="1"><syl wordpos="s">bi</syl></verse>\n'
                            '</note>'),
                     why="Without the language and script, \"bi\" could be Persian, a transliteration, or anything else."),
    ),
    dict(
        id="lyr-printed", chapter="lyr", title="Copy the syllables as printed", formal_label="rule",
        formal="the print, not the dictionary",
        rule=("Sung syllables do not follow written words. In Massoudieh's transcription of Karimi's vocal radif (1985), "
              "p. 151, \"māl-o ǧāh-o tark-e\" is printed \"mā lo ǧā ho tar ke\": the consonant moves to the next "
              "syllable, and \"ho tar\" is even printed as one word, hotar. Later on the page \"nang\" is split around "
              "a long melisma as \"na …… ang\". Encode the syllables, their grouping and their lines exactly as printed. "
              "The words themselves are kept in the poem's own record (next lesson). Small notes here are the book's "
              "ornament notes, whose meaning is still unresolved in the dataset."),
        instrument="voice",
        layer=('<note xml:id="n1" pname="c" oct="5" dur="2">\n'
               '  <verse n="1" xml:lang="fa-Latn" translit="massoudieh-1985"><syl wordpos="s">mā</syl></verse>\n'
               '</note>\n'
               '<tuplet num="3" numbase="2">\n'
               '  <beam>\n'
               '    <note xml:id="n2" pname="b" oct="4" dur="8" accid.ges="koron">\n'
               '      <verse n="1" xml:lang="fa-Latn" translit="massoudieh-1985"><syl wordpos="s" {{1|con="u"}}>{{2|lo}}</syl></verse>\n'
               '    </note>\n'
               '    <note xml:id="n3" pname="c" oct="5" dur="8"/>\n'
               '    <note xml:id="n4" pname="b" oct="4" dur="8" accid.ges="koron"/>\n'
               '  </beam>\n'
               '</tuplet>\n'
               '<note xml:id="n5" pname="c" oct="5" dur="4">\n'
               '  <verse n="1" xml:lang="fa-Latn" translit="massoudieh-1985"><syl wordpos="s">ǧā</syl></verse>\n'
               '</note>\n'
               '<note xml:id="n6" pname="b" oct="4" dur="8" grace="unknown" accid.ges="koron">\n'
               '  <verse n="1" xml:lang="fa-Latn" translit="massoudieh-1985"><syl {{3|wordpos="i"}}>ho</syl></verse>\n'
               '</note>\n'
               '<note xml:id="n7" pname="c" oct="5" dur="2">\n'
               '  <verse n="1" xml:lang="fa-Latn" translit="massoudieh-1985"><syl {{4|wordpos="t"}}>tar</syl></verse>\n'
               '</note>'),
        notes=["The line printed after lo: a melisma.", "māl-o is sung, and printed, mā lo.",
               "ho, from ǧāh-o, begins the printed word hotar …", "… and tar, from tark-e, ends it."],
        mistake=dict(instrument="voice",
                     layer=('<note xml:id="n6" pname="b" oct="4" dur="8" grace="unknown" accid.ges="koron">\n'
                            '  <verse n="1" xml:lang="fa-Latn" translit="massoudieh-1985"><syl wordpos="i">ho</syl></verse>\n'
                            '</note>\n'
                            '<note xml:id="n7" pname="c" oct="5" dur="2">\n'
                            '  <verse n="1" xml:lang="fa-Latn" translit="massoudieh-1985"><syl wordpos="s">tar</syl></verse>\n'
                            '</note>'),
                     why="A word that is begun has to be ended, or the text cannot be read back."),
    ),
    dict(
        id="lyr-poem", chapter="lyr", title="The poem and its poet", formal_label="model",
        formal="gusheh ↦ poem(poet, form, couplets)",
        rule=("The poem is its own <work> with type=\"poem\": its first line as the title, the poet as <lyricist>, and "
              "its form. The gusheh's <mdiv> points to it with @decls, so you can ask which poem is sung in which gusheh "
              "across books. When a book prints the whole poem apart from the music, as Massoudieh does at the foot of "
              "the page, encode it after the music as a <div> of couplets: one <lg type=\"beyt\"> per couplet, one <l> "
              "per half-line. The gusheh is named Masnavi, but the poem is not a masnavi: it is three couplets of a "
              "ghazal by Saʿdi."),
        instrument="voice",
        head=('<workList>\n'
              '  <work xml:id="poem.saadi.bazl-e-mal" {{1|type="poem"}}>\n'
              '    <title xml:lang="fa">بذل مال و جاه و ترک نام و ننگ</title>\n'
              '    {{2|<lyricist><persName>Saʿdi</persName></lyricist>}}\n'
              '    <notesStmt><annot type="form">ghazal (three couplets printed)</annot></notesStmt>\n'
              '  </work>\n'
              '</workList>'),
        mdivs=('<mdiv type="dastgah" class="#mode.segah">\n'
               '  <mdiv type="gusheh" n="10" label="Matnawi-ye-Moḫalef" {{3|decls="#poem.saadi.bazl-e-mal"}}>\n'
               '    <score>…</score>\n'
               '  </mdiv>\n'
               '</mdiv>'),
        score_post=('<div type="lyrics" xml:lang="fa">\n'
                    '  {{4|<lg type="beyt">}}<l>بذل مال و جاه و ترک نام و ننگ</l><l>در طریق عشق اول منزل است</l></lg>\n'
                    '  <lg type="beyt"><l>گر بمیرد طالبی در بند دوست</l><l>سهل باشد زندگانی مشکل است</l></lg>\n'
                    '  <lg type="beyt"><l>سعدیا نزدیک رای عاشقان</l><l>خلق مجنونند و مجنون عاقل است</l></lg>\n'
                    '</div>'),
        notes=["This work is a poem.", "Its poet.", "This gusheh sets that poem.", "One couplet, two half-lines."],
        mistake=dict(instrument="voice",
                     mdivs=('<mdiv type="dastgah" class="#mode.segah">\n'
                            '  <mdiv type="gusheh" n="10" label="Matnawi-ye-Moḫalef" decls="#poem.saadi">\n'
                            '    <score>…</score>\n'
                            '  </mdiv>\n'
                            '</mdiv>'),
                     why="@decls has to point to the poem's record, or the link between gusheh and poem is lost."),
    ),
    dict(
        id="lyr-inserted", chapter="lyr", title="Words the singer adds", formal_label="rule",
        formal="sung text − inserted − repeated = the poem",
        rule=("Singers add words that are not in the poem, such as ey, jānam or āmān, and repeat words of it. Mark those "
              "syllables with @class=\"#lyric.inserted\" or \"#lyric.repeated\". The checker then reads the line twice: "
              "as sung, and as the poem. These two tokens are a starting set, like every vocabulary here except the grammar. "
              "Suppose a singer sings jānam before ʿešq:"),
        instrument="voice",
        layer=('<note xml:id="n1" pname="a" oct="4" dur="8">\n'
               '  <verse n="1" xml:lang="fa-Latn" translit="example"><syl wordpos="i" con="d" {{1|class="#lyric.inserted"}}>jā</syl></verse>\n'
               '</note>\n'
               '<note xml:id="n2" pname="g" oct="4" dur="8">\n'
               '  <verse n="1" xml:lang="fa-Latn" translit="example"><syl wordpos="t" class="#lyric.inserted">nam</syl></verse>\n'
               '</note>\n'
               '<note xml:id="n3" pname="b" oct="4" dur="4" accid.ges="koron">\n'
               '  <verse n="1" xml:lang="fa-Latn" translit="example"><syl wordpos="s">ʿešq</syl></verse>\n'
               '</note>'),
        notes=["Sung, but not part of the poem."],
        mistake=dict(instrument="voice",
                     layer=('<note xml:id="n1" pname="a" oct="4" dur="4">\n'
                            '  <verse n="1" xml:lang="fa-Latn" translit="example"><syl wordpos="s" class="#lyric.insert">jānam</syl></verse>\n'
                            '</note>'),
                     why="A misspelled token is not declared, so it is caught instead of silently meaning nothing."),
    ),
]

# ------------------------------------------------------------------ vocab: open vocabulary
LESSONS += [
    dict(
        id="vocab-mode", chapter="vocab", title="A mode or gusheh that is not listed", formal_label="rule",
        formal="declare it, then point to it",
        rule=("The shared vocabulary is a starting set, not a closed list. Only the grammar's tokens are fixed, because "
              "they are the paper's grammar. If a book has an āvāz, a gusheh or a school that is not listed, declare it in "
              "the file's own <classDecls>, where it belongs, and then point to it. Here the book has Bayāt-e Kord, which "
              "some radifs treat as an āvāz of Shur, and the gusheh Salmak. Give a gusheh one <label> for each spelling "
              "you find, so books that spell it differently still meet. The checker accepts anything declared and lists "
              "what the file added, so a reviewer sees the extensions. A token nobody declared is still an error, which "
              "catches typos."),
        vocab_add=[("mode.shur",
                    '{{1|<category xml:id="mode.bayat-e-kord" type="avaz">}}\n'
                    '  <label>Bayāt-e Kord</label>\n'
                    '  <label xml:lang="fa">بیات کرد</label>\n'
                    '</category>\n'
                    '{{2|<category xml:id="gusheh.shur.salmak" type="gusheh">}}\n'
                    '  <label>Salmak</label>\n'
                    '  <label xml:lang="fa">سلمک</label>\n'
                    '</category>')],
        mdivs=('<mdiv type="dastgah" class="#mode.shur" label="Shur">\n'
               '  <mdiv type="gusheh" label="Salmak" {{3|class="#gusheh.shur.salmak"}}>\n'
               '    <score>…</score>\n'
               '  </mdiv>\n'
               '</mdiv>\n'
               '<mdiv type="avaz" {{4|class="#mode.bayat-e-kord"}} label="Bayāt-e Kord">\n'
               '  <mdiv type="gusheh" label="Darāmad">\n'
               '    <score>…</score>\n'
               '  </mdiv>\n'
               '</mdiv>'),
        notes=["A new āvāz, declared inside Shur: that is its parent.",
               "A gusheh of Shur, with its spellings.",
               "This section is that gusheh, whatever this book calls it.",
               "Used like any listed āvāz."],
        mistake=dict(mdivs=('<mdiv type="avaz" class="#mode.bayat-e-kord" label="Bayāt-e Kord">\n'
                            '  <mdiv type="gusheh" label="Darāmad">\n'
                            '    <score>…</score>\n'
                            '  </mdiv>\n'
                            '</mdiv>'),
                     why="Anything can be added, but it has to be declared first. That keeps every token defined and catches misspellings."),
    ),
    dict(
        id="vocab-source", chapter="vocab", title="A new way a meaning was settled", formal_label="rule",
        formal="declare it, then use its label",
        rule=("Meaning sources and glyph statuses are vocabularies too: radif-meaning-sources and radif-glyph-status. "
              "The paper expects some meanings to come from consulting transcribers or their students, which is not one "
              "of the four sources. Declare it, and write its label as the value. Suppose a student of the transcribers "
              "confirmed that the wavy line in Ebrahimi and Samadpour 1998 is a trill: the glyph gets its meaning, and "
              "the source says how."),
        vocab_add=[("radif-meaning-sources",
                    '<category xml:id="source.consultation-with-students">\n'
                    '  {{1|<label>consultation with the transcriber\'s students</label>}}\n'
                    '  <desc>Meaning given by a student of the transcriber.</desc>\n'
                    '</category>')],
        instrument="setar",
        scoredef=('<symbolTable>\n'
                  '  <symbolDef xml:id="conv.ebrahimi-and-samadpour-1998.unk" class="#tr.trill">\n'
                  '    <symName>tr.trill</symName>\n'
                  '    {{2|<symProp><propName type="local">meaning_source</propName><propValue>consultation with the transcriber\'s students</propValue></symProp>}}\n'
                  '    <graphic target="../../osf_upload/glyphs/ebrahimi-and-samadpour-1998_A157_0.png" mimetype="image/png"/>\n'
                  '  </symbolDef>\n'
                  '</symbolTable>'),
        notes=["The label is the value.", "Used like any listed source."],
        mistake=dict(instrument="setar",
                     scoredef=('<symbolTable>\n'
                               '  <symbolDef xml:id="conv.ebrahimi-and-samadpour-1998.unk" class="#tr.trill">\n'
                               '    <symName>tr.trill</symName>\n'
                               '    <symProp><propName type="local">meaning_source</propName><propValue>asked a student</propValue></symProp>\n'
                               '  </symbolDef>\n'
                               '</symbolTable>'),
                     why="A free-text source cannot be compared across editions. Declare it once, then every edition can use it."),
    ),
    dict(
        id="vocab-sign", chapter="vocab", title="A sign of your own", formal_label="rule",
        formal="your token, beside the grammar",
        rule=("The note-level grammar stays closed: its tokens and rules are the paper's. A sign it does not cover can "
              "still be encoded, with a token of your own. Declare it, preferably in a taxonomy of your own so it is clearly "
              "not part of the grammar, and use it in @class like any other token. The checker lists it next to the "
              "note's record but applies no grammar rules to it. An example is Vaziri's pushideh: play the note about "
              "4 cm further along the string."),
        vocab_add=[("classDecls",
                    '{{1|<taxonomy xml:id="my-signs">}}\n'
                    '  <head>Signs outside the radif grammar</head>\n'
                    '  <category xml:id="x.pushideh">\n'
                    '    <label>pushideh</label>\n'
                    '    <label xml:lang="fa">پوشیده</label>\n'
                    '    <desc>Play about 4 cm further along the string (Vaziri).</desc>\n'
                    '  </category>\n'
                    '</taxonomy>')],
        layer='<note xml:id="n1" pname="c" oct="5" dur="4">\n  <artic class="#st.rast"/>\n</note>',
        controls='<dir staff="1" startid="#n1" {{2|class="#x.pushideh"}}>pushideh</dir>',
        notes=["Your own taxonomy, apart from the grammar.", "The sign on the note: your token."],
        mistake=dict(vocab_add=[("classDecls",
                                 '<taxonomy xml:id="my-signs">\n'
                                 '  <head>Signs outside the radif grammar</head>\n'
                                 '  <category xml:id="x.pushideh">\n'
                                 '    <label>pushideh</label>\n'
                                 '  </category>\n'
                                 '</taxonomy>')],
                     layer='<note xml:id="n1" pname="c" oct="5" dur="4">\n  <artic class="#st.rast"/>\n</note>',
                     controls='<dir staff="1" startid="#n1" class="#x.pushide">pushideh</dir>',
                     why="A misspelled token is not declared, so the checker stops it instead of silently starting a new sign."),
    ),
]

# Reference table: every entity of Figure 6, its fields, and where it goes in MEI.
EDITION_MAP = [
    ("Radif", "name, master, period, description",
     '<work>: <title>, <composer>, <creation><date>, <notesStmt><annot>'),
    ("Narration", "narrator, origin_instrument",
     '<expression type="narration">: <contributor role="performer">, <perfMedium>'),
    ("Transcription", "transcriber, year, instrument",
     '<expression type="transcription">: <contributor role="transcriber">, <creation><date>, <perfMedium>, <relation rel="isTransformationOf">'),
    ("Transcription school", "name, period",
     '<category xml:id="school.*"> in radif-taxonomy.xml; the transcription\'s <classification><term class="#school.*">'),
    ("Symbol convention", "glyph, semantic_id, positional_rule, description",
     'school file: <symbolTable class="#school.*">, one <symbolDef> each with @class, <symProp>, <annot>, <graphic>'),
    ("Edition", "engraver, publisher, year, pages, notation_style, staff_type, lyric_script, annotation_language",
     '<manifestation>: <titleStmt><contributor role="engraver">, <pubStmt>, <physDesc><extent unit="pages">, <annot type="…">, <relation rel="isEmbodimentOf">'),
    ("Copy of the edition", "digitization_method",
     '<item> in the manifestation\'s <itemList>, <annot type="digitization_method">'),
    ("Transcription convention", "glyph, semantic_id, positional_rule, preface_page, source, derived_from",
     'the edition\'s <scoreDef><symbolTable><symbolDef>: @class, <symProp>, <graphic>; derived_from = @corresp to the school\'s <symbolDef>'),
    ("Uncertainty", "glyph, candidate_readings, reason",
     '<symbolDef> with no @class; <symProp> status = unresolved, candidate_reading, reason'),
    ("Modes, Dastgah, Avaz", "id, name, parent_dastgah",
     '<category xml:id="mode.*"> in radif-taxonomy.xml (an āvāz inside its dastgāh); <mdiv type="dastgah|avaz" class="#mode.*">'),
    ("Gusheh", "id, name, name_variants",
     '<mdiv type="gusheh" label="…" class="#gusheh.*"> inside its dastgāh or āvāz; <category type="gusheh"> with one <label> per name variant'),
    ("Sign in the music", "glyph used",
     '@altsym on the sign → the edition\'s <symbolDef>'),
    ("Page", "page number, scan",
     '<pb n="…" facs="#…">; <facsimile><surface><graphic>'),
]
