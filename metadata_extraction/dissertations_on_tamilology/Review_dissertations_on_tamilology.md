# Review items — Dissertations on Tamilology (TVA_BOK_0008971)

Last updated: 2026-12-05

Items to check by hand in `metadata_extraction/dissertations_on_tamilology/output/dissertations_on_tamilology.csv`
(1,238 records, index 1–1238, PDF pages 10–245). Numbers below are the book's
serial numbers (`source_index_number`). PDF page = printed page + 9.

Corrections belong in the per-page cache files
(`metadata_extraction/dissertations_on_tamilology/cache/TVA_BOK_0008971/page_NNN.json`); the CSV is rebuilt
from them and a direct edit to the CSV is lost on the next rebuild.

## How the records were made

- Pages 10–109 (entries 1–523) were transcribed in an earlier session.
- Pages 110–245 (entries 524–1238) were transcribed by Claude Opus 5.5 subagents
  reading the page images, five pages per agent. No second reader has checked
  them. Spot checks done: page 165 (entries 816, 818 have no "T"); ḷ/ḻ re-checks
  on pages 130–149.
- Text is copied as printed, including misprints. 935 records carry an
  `extraction_notes` entry, mostly doubtful diacritics and misprints kept as-is.
- The book's Title Index (PDF page 246 onwards) has not been transcribed. It
  could be used to cross-check titles against serial numbers.

## File-wide items

### Missing required field: author (212 records)

The SRD marks Author as required. The transcribers report these as not printed
in the book; 209 are Madurai entries and 3 Annamalai. Not independently verified.

66, 67, 93, 111, 247, 250, 251, 254, 256, 262, 263, 264, 274, 278, 286, 287, 288,
293, 295, 299, 300, 301, 305, 309, 312, 315, 316, 318, 319, 320, 324, 326, 328,
333, 334, 339, 340, 342, 343, 344, 348, 353, 356, 357, 359, 363, 365, 366, 368,
369, 370, 374, 381, 385, 387, 390, 392, 402, 403, 404, 405, 407, 410, 413, 419,
420, 422, 423, 432, 452, 454, 455, 462, 472, 488, 489, 505, 507, 512, 522, 524,
527, 538, 546, 548, 549, 555, 557, 574, 575, 578, 580, 581, 586, 591, 592, 593,
596, 597, 598, 600, 601, 602, 603, 609, 610, 611, 612, 613, 614, 615, 616, 618,
619, 620, 627, 628, 629, 630, 631, 632, 634, 636, 637, 638, 639, 649, 653, 654,
655, 690, 695, 699, 700, 702, 703, 704, 707, 709, 717, 719, 722, 732, 742, 743,
747, 748, 761, 765, 773, 775, 787, 809, 811, 819, 822, 827, 832, 835, 836, 839,
840, 841, 860, 881, 910, 916, 930, 932, 938, 941, 942, 943, 949, 956, 964, 966,
975, 977, 981, 984, 985, 990, 991, 1006, 1007, 1008, 1013, 1016, 1018, 1019,
1021, 1027, 1029, 1031, 1040, 1042, 1043, 1044, 1046, 1047, 1048, 1055, 1059,
1068, 1072, 1073, 1080, 1084, 1097, 1196, 1237

### Other empty or irregular fields

| Item | Entries |
|---|---|
| No language | 477 |
| No degree | 766, 937 |
| No institution | 178 (no code), 766 (code "CL", not in the book's list) |
| No date | 90 records |
| Year is not a plausible four-digit year | 25 ("197"), 633 ("1671"), 924 ("148") |
| Degree spelled two ways | "DPhil": 160, 1200, 1210; "D Phil": 1197, 1201 |
| Both abstract and contents filled (rule is one or the other) | 35, 59, 64, 74, 84, 95, 99, 104, 124, 129, 204, 205, 226, 241, 253, 281, 285, 289, 308, 389, 395, 435, 440, 446, 457, 461, 464, 470, 490, 496, 497 |
| Curly apostrophes (elsewhere straight) | 151, 152, 167, 205, 559, 564, 566, 572, 656 |

`supervisor`, `contributors`, `discipline_department` and `url` are empty for
every record; the book does not give them.

### Supplement has no subjects

Entries 1218–1238 are the book's Supplement, which restarts alphabetically
without subject headings. Their subject is "Supplement" and `subject_group` is
empty. They need subjects assigned by hand.

### Language label follows the printed letter

Language is "Tamil" only where a "T" is printed after the title, otherwise
"English" (544 records). Many English-labelled records have Tamil-looking
titles; on page 165 this was confirmed correct (816's contents are in English),
but the rest were not checked one by one. Known cases where the printed letter
and the title language disagree, kept as printed:

- English title with a printed "T" (labelled Tamil): 847, 1060, 1069, 1136.
- Tamil-looking title with no letter (labelled English), as reported by the
  transcribers: 611, 665, 788, 790, 798, 799, 800, 804, 805, 807, 812, 813, 816,
  818, 820, 828, 837, 852, 862, 864, and others on pages 175–179 (867, 872–875,
  877, 878, 882).

### Publication lines have no field

Lines such as "Published. 1973 Jayakumari Stores, Nagercoil" or "In press" are
kept in `extraction_notes` only:

204, 457, 563, 564, 582, 624, 643, 646, 652, 718, 728, 733, 734, 746, 756, 766,
859, 861, 911, 920, 926, 927, 944, 1022, 1071, 1077, 1085, 1089, 1091, 1093,
1106, 1111, 1126, 1137, 1142, 1185, 1188, 1189, 1197, 1200, 1207, 1211, 1212,
1216

### ḷ versus ḻ

The typeface prints ḷ with a dot under the l and ḻ with a short bar; they only
separate under 3–5× zoom. Every reading was made from the printed mark, not the
expected spelling. This applies to pages 110–245; how pages 10–109 handled the
distinction is not known, and they were not re-checked for it.

Printed mark goes against the usual spelling (kept as printed):

- Dot where ḻ is usual: 582 "Aḷukai", "Iḷivaral"; 583 "tamiḷ"; 598 "Vaḷipāṭṭu";
  600 "kūṟṟātaḷ"; 602 "Muttamiḷ", "niḷalum"; 621 "Paltoḷil"; 627 "iḷaṇkō";
  648 "miḷira"; 655 "maḷitta"; 773 "varaḷāṟṟil"; 791 "piḷḷaittamiḷum";
  836 "tamiḷ"; 859 "Vaḷakkuc"; 928 "Tamiḷ"; 1024 "Tamiḷk"; 1033 "Vāḷkkai";
  1091 "Toḷkāppiyam" (possibly a blemish); 1185 "vaḷipāṭu"; 1216 "vaḷipāṭu",
  "nūḷkaḷ".
- Bar where ḷ or plain l is usual: 1049 "nūḻkaḷ"; 1082 "mērkōḻ"; 1230 "Ciḻa".
- No mark where one is usual: 686 "vali"; 898 "mālai"; 901 "cōlaṉ's";
  1082 "vālkkaik"; 1115 "cōla"; 1122 "Tirukkalukkuṉṟam"; 1189 "valipāṭu".

Mark too faint or broken to be sure (best reading given): 525, 530, 541, 543,
544, 546, 579, 590, 600, 616, 617, 681, 745, 799, 809, 811, 817, 819, 827, 843,
851, 881, 901, 911, 940, 945, 965, 967, 996, 1010, 1044, 1067, 1074, 1081,
1099, 1101, 1188, 1216.

## Entry-level items (entries 524–1238)

### Dates, pages, codes and degrees

| Entry | Item |
|---|---|
| 611 | Line prints "1969 MA Mi 297", year before degree; last digit of year malformed. No "T" after the title. |
| 633 | Year printed "1671", probably a misprint for 1971; recorded as printed. |
| 647 | University code printed before the year ("MA K 1975"); fields filled normally. |
| 726 | Year "1975" and pages "2+144+5" are poorly printed. |
| 766 | Prints "Mohamed Mohamed Uwise 1951 CL 131": no degree, and "CL" is not in the abbreviation list (may mean Ceylon). Institution and degree left empty. |
| 864 | Last digit of page count "146" is blurred. |
| 924 | Year printed "148", a digit missing; recorded as printed. |
| 937 | No degree printed ("Venkatesan, M 1975 A 106+9"). |
| 952 | Sign in the page count badly printed; read as "119+13". |
| 961 | Year prints as "i972"; recorded as 1972. |
| 996 | Year prints with a broken first digit (":972"); recorded as 1972. |
| 1086 | Author prints "Annamalai Sp" with no comma; university Mi. |
| 1126 | Page count prints "+ 189" with no number before the plus sign. |
| 1128 | Last page figure read as 58; the 8 could be a 3. |
| 1140 | Prints "Satakopa Ramanujacharya, A  M MOL 1935". Recorded as author "…, A M", degree "MOL"; the "M" could belong to the degree. Last digit of the year is broken. |
| 1152 | Contents item 4 prints "188?-1854" with a broken digit; read as 1880. |
| 1163 | Page count "ix+111+327+18+2" as printed; "111" may be roman iii. |
| 1182 | Page count prints "2+125×3+25"; the "×" was read as "+". |
| 1197 | Prints "Mariasusai Dhavamony, D Phil O" with no year; "Published. 1971" is in notes, year empty. |
| 1201 | Prints "Pritimadhab Ray, D Phil 1971 C". "C" is Calicut in the book's list; may be a misprint for Calcutta ("Ca"). |
| 1208 | Pages print "11 + 276 + 5"; "11" may be roman ii. |
| 1212 | Year printed before the degree. |
| 1214 | University code printed "C". |
| 1217 | Serial printed "1 217" with a space; recorded as 1217. |

### Authors

| Entry | Item |
|---|---|
| 588 | Author printed "Sundara jopita Raj", lower-case j. |
| 729 | "Vidyasagar": the s is badly broken. |
| 750 | "Alagappan, Ar": "Ar" taken as part of the name, not the Aligar code; code is A. |
| 844 | First letters of the author smudged; "Sikamani, M" is the best reading. |
| 944 | Author printed "Beula mercy, T. H", lower-case m; pages "4+104; xxv+145". |
| 979 | Author printed "Alphonsa," with no initial. |
| 1022 | Author line is "Doctor Nazeemdeen, S. P". |
| 1225 | "Ravidesikan": the d is broken. |
| 1235 | A period after the author's surname was changed to a comma (the one known place the print was not followed). |
| various | Author printed with no initial: 685, 694, 697, 701, 769, 772, 777, 779, 802, 810, 998, 1015, 1035. |

### Titles and contents

| Entry | Item |
|---|---|
| 561 | Contents numbered 1–6 then 8; no item 7. |
| 617, 622, 632 | Contents numbering misprinted (repeated or skipped numbers). |
| 623 | "Dārāsuram": second character broken; "ā" is the best reading. |
| 624 | Only annotation is "In press"; placed in abstract. |
| 643 | "kīḻmakkaḷ": vowel corrected to ī under zoom during the ḷ/ḻ re-check. |
| 661, 666, 668 | "paḻalam", "Cittirakūḷap", "Kāṇḷattiṉ": re-read from 6× crops and are what the page shows; most likely wrong or damaged type standing for ṭ. |
| 674 | Contents print "Poru .pākupāṭu"; the ṭ seems to have dropped out. |
| 710, 712, 723 | Duplicated numbers in contents lists. |
| 711 | Whole contents list printed without diacritics. |
| 743 | "Tēmpāvaṇi-" ends one page, "oru" starts the next; recorded as "Tēmpāvaṇi oru", not joined. |
| 753 | Several oddities kept as printed ("Pāṭarporuḷai", "Īlakkiyattil", "Kaḷappaṇi- Tuṟai nūlkaḷ"). |
| 758 | Title prints "the eēra country", probably a misprint for "cēra". |
| 779 | Section heading printed "LITERARY VARITIES"; mapped to Literary Varieties by the script. |
| 784 | Contents print "metaphors-Prosody"; probably a misprinted full stop. |
| 787 | Chapter numbers printed "6 … 9 … 8", no 7. |
| 849, 850 | "Petlakēm" and "Petlakēṅ" both printed. |
| 859 | Publication line printed "Pubiished. 1970 Jayakumari Stores. Nagercoil". |
| 957 | Contents print "Muṭi." with a full stop where a hyphen should be; joined as "Muṭivurai". |
| 965, 966 | Identical titles, separate entries (Kerala and Madurai); 966 prints "Kuḻatai". |
| 979 | Continuation of the contents on PDF page 197 is badly printed; several words read by their repeated pattern. |
| 981 | Two contents items both numbered 13. |
| 984 | Contents item 10 reads "Maṉōṉmaṇryam", apparent misprint. |
| 1021 | "camutā" / "yamum" split at a line end with no hyphen; joined as "camutāyamum". |
| 1072, 1073 | Same title printed as two separate entries. |
| 1120 | Chapter after 9 printed "13", so "13" appears twice. |
| 1159 | "pōr": vowel broken; could be ē. |
| 1181, 1188 | Repeated contents item numbers. |
| 1199 | "paṭai" followed by a raised dot; kept as printed. |
| various | Words split at a line end with no hyphen, kept as two words: 528, 535, 539, 830, 865, 876, 879, 884. |

Smaller misprints and faint vowels (ā that looks like ī, plain n or r where ṉ or
ṟ is expected, English typos such as "critieal", "ninteenth", "histroy") are
recorded per entry in `extraction_notes` and are not repeated here.

## Entries 1–523 (earlier session)

These were not reviewed in the sessions that produced this file, beyond the
file-wide lists above. In particular:

- 31 of them have both abstract and contents filled (listed above).
- 285 carry an `extraction_notes` entry that has not been read through.
- It is not known whether ḷ/ḻ readings there were made under zoom, so treat
  them as less certain than in entries 524–1238 until checked.
