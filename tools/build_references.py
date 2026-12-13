#!/usr/bin/env python3
"""Check the links of the Code of Administrative Offences to its own anchors, and pin provisions that do not agree.

Every link of the text to an anchor of the same text is read: the article and
the part its words name, and the article and the part its anchor stands in.

Pinned by their wording: the lists of articles 221, 222, 218, 219, 255 and 288
that say who hears a case and who draws up a protocol, for the articles and
parts they skip, name twice or name after exclusion; a penalty only a court may
impose in a case a court does not hear; the one-day term of article 277 against
the three days of article 277-2; three repeated offences fined less than the
first one.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = ROOT.parent / "source-of-truth"
DEFAULT_SKELETON = ROOT.parent / "skeleton"

CORPUS_COMMIT = "736055ecb1cecf8a1a739a04ae59545ebcbd44fd"
SKELETON_COMMIT = "19efb0127dc0829e390e164e9a661e62ed630a57"
SOURCE_SHA256 = "3293361485b42657a2fd5fc686e196c3d4987e95e2076b4b0251d962e25759b0"
NREG = "8073-10"
ACT_DIR = "8073-10"
SKELETON_SLUG = "8073-10"
SKELETON_LEAN = "administrativeOffenses"
EDITION_DATE = "2026-11-15"
EXPECTED_ARTICLES = 784

HEADING_RE = re.compile(r"^###### Стаття\s+(\d+(?:\s*-\s*\d+)*)\.?\s*(.*)$")
SECTION_RE = re.compile(r"^#{1,5}\s+\S")
LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")

LIB = "KupapReferences"
TITLE_ON_NEXT_LINE = True
BODY_NOTES = frozenset()

# (line, name, wording on the softened line, the words it must capture, their values)
PINS = [
    (11343, "courtsRangeAround1733", r"172 4 172 20 (173) (173 2) (173 4) (173 7) частинами другою і третьою статті 173 8", ("173", "173 2", "173 4", "173 7"), (1730000, 1730200, 1730400, 1730700)),
    (12360, "policeRangeAround1733", r" (173) (173 2) (173 4) (173 6) (173 7) частини друга і третя статті 173 8", ("173", "173 2", "173 4", "173 6", "173 7"), (1730000, 1730200, 1730400, 1730600, 1730700)),
    (11304, "commissionPartOf154", r"149 152 частиною (\S+) статті 154 статтями 155 155 2", ("першою",), (1,)),
    (11343, "courtsPartOf154", r"статтями 146 149 1 частиною (\S+) статті 154 статтею 155 1", ("другою",), (2,)),
    (837, "minorsPartOf154", r"статтею 139 частиною (\S+) статті 154 частиною другою статті 156", ("третьою",), (3,)),
    (5418, "thirdSanctionOf154", r"^тягнуть за собою накладення штрафу на громадян від ста до двохсот неоподатковуваних мінімумів доходів громадян (з конфіскацією тварин)", ("з конфіскацією тварин",), (3,)),
    (1158, "postsBanBy", r"^позбавлення права обіймати певні посади або займатися певною діяльністю заборона здійснення лобіювання призначаються (судом) строком на (\S+) рік", ("судом", "один"), (1,)),
    (7605, "verifierSanction", r"на посадових осіб верифікатора .* (з позбавленням права обіймати певні посади або займатися певною діяльністю) строком на один рік$", ("з позбавленням права обіймати певні посади або займатися певною діяльністю",), (1720102,)),
    (12021, "verifierHeardBy", r"технічного регулювання розглядає справи про адміністративні правопорушення передбачені статтями (172 1 2) і 188 9 цього кодексу$", ("172 1 2",), (1720102,)),
    (11343, "courtsHear44And89", r"частиною першою статті (44) статтею 44 1 .* статтями 85 1 88 88 2 (89) 90 91", ("44", "89"), (440000, 890000)),
    (11370, "policeHear44And89", r"частина перша статті (44) стаття (89) частина друга статті 106 1", ("44", "89"), (440000, 890000)),
    (13471, "heardWithinADay", r"^справи про адміністративні правопорушення передбачені статтею 42 2 частиною першою статті 44 статтями 44 1 106 1 106 2 162 .* 203 206 1 розглядаються протягом (доби)", ("доби",), (1,)),
    (13489, "summonsDaysBefore", r"^повістка особі яка притягається до адміністративної відповідальності вручається не пізніш як за (\S+) доби до дня розгляду справи в суді", ("три",), (3,)),
    (12718, "protocolBodies", r"віднесено до відання органів зазначених у статтях (222) (244 21) (244 24) цього кодексу", ("222", "244 21", "244 24"), (2220000, 2442100, 2442400)),
    (12183, "auditBodyHears", r"^орган суспільного нагляду за аудиторською діяльністю розглядає справи .* стаття (163 16) крім", ("163 16",), (2442200,)),
    (13969, "parkingAppealParts", r"частини перша третя та (\S+) статті 122 частини перша друга та восьма статті 152 1", ("шоста",), (1, 3, 6)),
    (11325, "parkingInspectorParts", r"частинами першою третьою і (\S+) статті 122 частинами першою другою та восьмою статті 152 1", ("сьомою",), (1, 3, 7)),
    (11343, "courtsPartsOf181", r"частинами першою другою і (\S+) статті 181 частиною другою статті 182", ("третьою",), (1, 2, 3)),
    (8472, "excludedPartOf181", r"^частину (третю) статті 181 виключено", ("третю",), (3,)),
    (3156, "architectFirstFine", r"від (\S+) до (\S+ \S+) неоподатковуваних мінімумів доходів громадян$", ("двох", "трьох тисяч"), (2000, 3000)),
    (3162, "architectRepeatFine", r"від (\S+ \S+ \S+) до (\S+ \S+ \S+) неоподатковуваних мі", ("однієї тисячі п'ятисот", "однієї тисячі семисот"), (1500, 1700)),
    (3174, "officialFirstFine", r"^тягнуть за собою накладення штрафу на посадових осіб від (\S+) до (\S+) неоподатковуваних", ("п'ятисот", "шестисот"), (500, 600)),
    (3180, "officialRepeatFine", r"^тягнуть за собою накладення штрафу на посадових осіб від (\S+) до (\S+ \S+) неоподатковуваних", ("двохсот", "двохсот п'ятдесяти"), (200, 250)),
    (3771, "boatFirstFine", r"^тягне за собою попередження або накладення штрафу в розмірі (\S+ \S+) неоподатковуваних", ("двадцяти п'яти",), (25,)),
    (3777, "boatRepeatFine", r"^тягне за собою накладення штрафу в розмірі (\S+) неоподатковуваних", ("двадцяти",), (20,)),
    (11304, "commissionHears1891", r"статтями 183 185 12 186 189 (189 1) 212 1 цього кодексу$", ("189 1",), (1890100,)),
    (11343, "courtsHear1891", r"частиною (першою) статті 189 1 статтями 189 3", ("першою",), (1,)),
    (11931, "assayHears1891", r"частина (друга) статті 189 1$", ("друга",), (2,)),
    (11676, "militaryOfficeExcept", r"статті 210 210 1 211 крім правопорушень вчинених військовозобов.?язаними чи (резервістами) які перебувають у запасі служби безпеки україни або (служби зовнішньої розвідки україни)",
     ("резервістами", "служби зовнішньої розвідки україни"), (235,)),
    (11709, "securityServiceTakes", r"у частині правопорушень вчинених військовозобов.?язаними чи (резервістами) які перебувають у запасі служби безпеки україни$", ("резервістами",), (2350200,)),
    (11721, "intelligenceServiceTakes", r"статті 210 210 1 211 у частині правопорушень вчинених (військовозобов.?язаними служби зовнішньої розвідки україни)$", ("військовозобов'язаними служби зовнішньої розвідки україни",), (2350300,)),
    (14434, "roadFineTerm", r"^у разі несплати штрафу особами зазначеними у частинах першій та другій статті 14 2 цього кодексу (протягом 30 днів з дня набрання законної сили постановою)", ("протягом 30 днів з дня набрання законної сили постановою",), (30,)),
    (14449, "transportFineTerm", r"^у разі несплати штрафу особами зазначеними у частині першій цієї статті постанова .* (підлягає примусовому виконанню протягом 30 днів) з дня набрання нею законної сили$", ("підлягає примусовому виконанню протягом 30 днів",), (30,)),
    (11304, "commissionWholeArticles", r"статтею (181 1) частиною першою статті 182 статтями (183) 185 12 186 189", ("181 1", "183"), (1810100, 1830000)),
    (11370, "policeWholeArticles", r"статті 180 (181 1) частина перша статті 182 статті (183) 192 194 195", ("181 1", "183"), (1810100, 1830000)),
    (11418, "rescueWholeArticles", r"статті (183) 185 14 188 8$", ("183",), (1830000,)),
    (11304, "commissionHears1041", r"статтями 45 46 92 99 103 1 103 2 104 (104 1) статтею 136", ("104 1",), (1040100,)),
    (11910, "farmInspectionHears", r"статті (104 1) (108)$", ("104 1", "108"), (1040100, 1080000)),
    (3630, "tractorSanction", r"^тягне за собою накладення штрафу від шести до двадцяти неоподатковуваних мінімумів доходів громадян або (позбавлення права керування) зазначеними машинами на строк до (\S+) місяця$", ("позбавлення права керування", "одного"), (1080000,)),
    (11916, "chiefInspectorMay", r"^1 головний державний інспектор сільського господарства україни (штраф) на громадян до", ("штраф",), (1,)),
    (11919, "regionalInspectorsMay", r"^2 головні державні інспектори сільського господарства .* їх заступники (штраф) на громадян до", ("штраф",), (2,)),
    (11922, "inspectorsMay", r"^3 старші державні інспектори сільського господарства державні інспектори сільського господарства (штраф) на громадян до", ("штраф",), (3,)),
    (11688, "trafficPoliceRange", r"статтями (124 1) (126) статтею 132 1 цього кодексу", ("124 1", "126"), (1240100, 1260000)),
    (4416, "excludedInsideRange", r"статт\S+ (124 2) .*виключено", ("124 2",), (1240200,)),
    (888, "ownersLiableFor", r"частиною другою статті (122 2) частинами другою і третьою статті (132 1) цього кодексу зафіксовані", ("122 2", "132 1"), (1220200, 1320100)),
    (14404, "enforcementNames", r"передбачені статтею (132 2) цього кодексу та про порушення правил зупинки", ("132 2",), (1320200,)),
    (11304, "commissionPartOf182", r"(частиною першою статті 182) статтями 183", ("частиною першою статті 182",), (182, 1)),
    (11370, "policePartOf182", r"(частина перша статті 182) статті 183", ("частина перша статті 182",), (182, 1)),
    (11319, "firstBodyPartOf1521", r"частинами першою п.?ятою та (восьмою) статті 152 1 статтею 159", ("восьмою",), (8,)),
    (11325, "parkingPartOf1521", r"частинами першою другою та (восьмою) статті 152 1 цього кодексу", ("восьмою",), (8,)),
    (11370, "policePartOf1521", r"частини шоста сьома і (восьма) статті 152 1", ("восьма",), (8,)),
    (11628, "firstPartsOf1666", r"частини (третя) (шоста) статті 166 6", ("третя", "шоста"), (3, 4, 5, 6)),
    (11652, "secondPartsOf1666", r"частини (третя) (четверта) статті 166 6", ("третя", "четверта"), (3, 4)),
    (11457, "waterTransportWhole", r"статті 114 115 116 116 1 (116 2) 116 3", ("116 2",), (1160200,)),
    (11370, "policePartOf1162", r"частина четверта статті (116 2) стаття 117", ("116 2",), (1160200,)),
    (12751, "fireBrigadeProtocols", r"статті (120) (175) (188 8)$", ("120", "175", "188 8"), (1200000, 1750000, 1880800)),
    (12880, "noProtocolFor", r"передбачених статтями 77 1 (120) (175) 175 2 175 3 (188 8) цього кодексу$", ("120", "175", "188 8"), (1200000, 1750000, 1880800)),
    (1314, "lrGeneralTermMonths", r"не пізніш як через (два) місяці з дня вчинення правопорушення", ("два",), (2,)),
    (1326, "lrBorderTermMonths", r"передбачених статтями (204 1) і (204 2) цього кодексу може бути накладено протягом (трьох) місяців з дня їх виявлення", ("204 1", "204 2", "трьох"), (3,)),
    (11385, "lrBorderServiceHears", r"статті (204 2) 204 4$", ("204 2",), (2040200,)),
    (4185, "lrVehiclesDefinedFor", r"під транспортними засобами у статтях (121) (126) (127 1) (128 1) частинах першій і другій статті (129) статтях (132 1) (133 1) (133 2) (139) і (140) слід розуміти", ("121", "126", "127 1", "128 1", "129", "132 1", "133 1", "133 2", "139", "140"), (1210000, 1220000, 1230000, 1240000, 1250000, 1260000, 1270100, 1280000, 1280100, 1290000, 1320100, 1330100, 1330200, 1390000, 1400000)),
    (4656, "lrVehiclesUsedIn", r"^(керування транспортними засобами) особами в стані алкогольного", ("керування транспортними засобами",), (1300000,)),
    (11778, "lrPlantBodyHears", r"законодавства про карантин рослин стаття (172 1 1)$", ("172 1 1",), (1720101,)),
    (11784, "lrPlantBodyCeiling", r"на посадових осіб до (вісімнадцяти) неоподатковуваних", ("вісімнадцяти",), (18,)),
    (7587, "lrPlantFine", r"на посадових осіб від (ста) до (двохсот) неоподатковуваних", ("ста", "двохсот"), (100, 200)),
    (11580, "lrLabourBodyHears", r"^2 за адміністративні правопорушення передбачені статтями (47) 58 94 і 188 4$", ("47",), (47,)),
    (11592, "lrLabourBodyCeiling", r"та його заступники штраф до (ста) неоподатковуваних", ("ста",), (100,)),
    (1701, "lrSubsoilFineOnOfficials", r"на посадових осіб від (двохсот) до (п.?ятисот) неоподатковуваних", ("двохсот", "п'ятисот"), (200, 500)),
    (13546, "lrDiscountBankingDays", r"50 відсотків розміру штрафу протягом (10) (банківських днів) з дня вчинення", ("10", "банківських днів"), (10,)),
    (14431, "lrDiscountDays", r"протягом (десяти) (днів) з дня вчинення", ("десяти", "днів"), (10,)),
    (13090, "lrLicenceSeizedFor", r"але не більше ніж на (три) місяці з моменту такого вилучення", ("три",), (3,)),
    (13093, "lrLicenceTermCalled", r"після закінчення (річного) строку тимчасового вилучення посвідчення водія", ("річного",), (1,)),
    (14530, "lrWarningOnTheSpot", r"у вигляді (попередження) на місці вчинення порушень передбачених статтями (116) 116 2 117", ("попередження", "116"), (116,)),
    (3873, "lrArticle116Sanction", r"^тягне за собою накладення (штрафу) в розмірі", ("штрафу",), (116,)),
    (12675, "lrInspectorFirstList", r"частини перша і третя статті 85 (стаття 87) стаття 89", ("стаття 87",), (87,)),
    (12739, "lrInspectorSecondList", r"^7 громадський інспектор з охорони довкілля статті 48 63 70 73 76 77 1 78 82 частини перша і третя статті 85 (стаття 89) щодо диких тварин", ("стаття 89",), (89,)),
    (12904, "lrDecisionSentWithinDays", r"протягом (п.?ятнадцяти) днів з дня винесення такої постанови", ("п'ятнадцяти",), (15,)),
    (13645, "lrDecisionSentWithinDaysToo", r"протягом (трьох) днів з дня її винесення", ("трьох",), (3,)),
]
# (name, wording on the softened line, the lines that must have it and no other)
GUARDS = [
    ("article1733Named", r"\b173 3\b", [8121]),
    ("article172102Named", r"\b172 1 2\b", [7593, 12021]),
    ("article16316Named", r"\b163 16\b", [6063, 11652, 12114, 12183]),
]

EXPECTED_COUNTS = {'reference': 1888, 'selfReference': 1, 'pin': 78}
EXPECTED_TALLIES = {'byKind': {'article': 575, 'bareArticle': 575, 'other': 239, 'part': 495, 'point': 4},
 'notInForce': [[12663, 1860200], [12663, 1860400]],
 'anchorMissing': [],
 'anchorElsewhere': [[837, 1830100, 1810100], [11343, 920100, 910100], [11457, 1180000, 1160300],
                     [11463, 1180100, 1810100], [11733, 900100, 910100], [12474, 920100, 910100]],
 'partElsewhere': [[837, 3, 5], [837, 2, 3], [888, 2, 3], [888, 2, 3], [978, 4, 7], [978, 5, 9], [978, 3, 5],
                   [1341, 12, 23], [1422, 3, 5], [1428, 6, 11], [1545, 3, 5], [2103, 2, 3], [2796, 3, 5],
                   [3087, 4, 7], [3099, 6, 11], [3111, 8, 15], [3123, 10, 19], [3177, 3, 5], [3195, 6, 11],
                   [3207, 9, 17], [3219, 11, 21], [3231, 13, 25], [3243, 15, 29], [3255, 17, 33],
                   [3792, 4, 7], [3804, 6, 11], [3816, 8, 15], [3828, 10, 19], [3888, 3, 5], [3900, 5, 9],
                   [3930, 3, 5], [3972, 5, 9], [4008, 4, 7], [4155, 6, 11], [4167, 8, 15], [4179, 10, 19],
                   [4242, 2, 3], [4365, 2, 3], [4377, 2, 3], [4539, 2, 3], [4686, 5, 9], [4725, 6, 11],
                   [5328, 6, 11], [5346, 3, 5], [5475, 3, 5], [5556, 3, 5], [5568, 5, 9], [6096, 2, 3],
                   [6330, 3, 5], [6393, 2, 3], [6426, 3, 5], [6438, 5, 9], [6480, 3, 5], [6615, 3, 5],
                   [6627, 6, 11], [7014, 3, 5], [7698, 2, 3], [7701, 2, 3], [8163, 2, 3], [8595, 3, 5],
                   [8613, 5, 9], [8922, 2, 3], [9384, 3, 5], [9396, 5, 9], [9549, 3, 5], [9549, 3, 5],
                   [9729, 4, 7], [10881, 12, 23], [11304, 2, 3], [11304, 4, 5], [11307, 2, 3], [11307, 4, 5],
                   [11319, 2, 3], [11319, 2, 3], [11319, 4, 5], [11328, 2, 3], [11343, 3, 5], [11343, 2, 3],
                   [11343, 2, 3], [11343, 4, 7], [11343, 3, 5], [11343, 5, 9], [11343, 2, 3], [11343, 3, 5],
                   [11343, 4, 7], [11343, 3, 5], [11343, 4, 7], [11343, 2, 3], [11343, 2, 3], [11343, 2, 3],
                   [11343, 2, 3], [11343, 3, 5], [11343, 2, 3], [11370, 2, 3], [11418, 2, 3], [11457, 3, 5],
                   [11466, 4, 7], [11475, 4, 7], [11475, 3, 5], [11505, 2, 3], [11520, 2, 3], [11520, 5, 9],
                   [11520, 2, 3], [11526, 2, 3], [11526, 3, 5], [11526, 5, 7], [11526, 2, 3], [11529, 3, 5],
                   [11529, 5, 7], [11529, 2, 3], [11559, 5, 9], [11565, 5, 9], [11628, 12, 23], [11652, 5, 9],
                   [11733, 5, 9], [11733, 2, 3], [11742, 5, 9], [11742, 2, 3], [11835, 3, 5], [11931, 2, 3],
                   [11964, 2, 3], [12009, 3, 5], [12012, 3, 5], [12114, 5, 9], [12360, 3, 5], [12360, 4, 7],
                   [12360, 3, 5], [12360, 5, 9], [12360, 2, 3], [12360, 3, 5], [12360, 4, 7], [12360, 3, 5],
                   [12360, 3, 5], [12360, 4, 7], [12360, 8, 15], [12360, 2, 3], [12384, 2, 3], [12390, 2, 3],
                   [12423, 2, 3], [12423, 4, 7], [12435, 2, 3], [12438, 4, 7], [12441, 2, 3], [12444, 2, 3],
                   [12447, 2, 3], [12447, 3, 5], [12471, 5, 9], [12477, 2, 3], [12483, 2, 3], [12522, 2, 3],
                   [12528, 2, 3], [12576, 4, 9], [12585, 5, 9], [12606, 3, 5], [12651, 4, 7], [12666, 2, 3],
                   [12715, 2, 3], [12727, 4, 7], [12727, 3, 5], [12742, 2, 3], [12754, 5, 9], [12754, 3, 5],
                   [12790, 6, 11], [12799, 2, 3], [12874, 3, 5], [12874, 3, 5], [12877, 2, 3], [13108, 3, 5],
                   [13141, 3, 5], [13141, 2, 3], [13315, 3, 5], [13450, 2, 3], [13471, 2, 3], [13633, 2, 3],
                   [13633, 2, 3], [13660, 2, 3], [13921, 7, 13], [15004, 3, 5], [15004, 2, 3]],
 'selfChecked': 1,
 'selfMissing': [],
 'duplicatePoints': []}

EXTRA_LEAN = [
    "/-- Neither the courts' list nor the police list names article 173-3, between 173-2 and 173-4. -/",
    "theorem article_173_3_is_skipped :",
    "    !courtsRangeAround1733.contains 1730300 ∧ !policeRangeAround1733.contains 1730300 := by",
    "  decide",
    "",
    "/-- Article 154: the commission hears part one, the court part two; the confiscation stands",
    "in the third sanction, which neither names. -/",
    "theorem part_three_of_154_is_heard_by_nobody :",
    "    thirdSanctionOf154.all (fun p => !commissionPartOf154.contains p && !courtsPartOf154.contains p) = true ∧",
    "      minorsPartOf154 = thirdSanctionOf154 := by",
    "  decide",
    "",
    "/-- Article 172-1-2 carries a ban only a court imposes; the body that hears it is not a court. -/",
    "theorem court_only_ban_outside_court : verifierSanction = verifierHeardBy := by",
    "  decide",
    "",
    "/-- Part one of article 44 and article 89 are given both to the courts and to the police. -/",
    "theorem two_bodies_for_the_same_case : courtsHear44And89 = policeHear44And89 := by",
    "  decide",
    "",
    "/-- A case heard within a day cannot have a summons served three days before the hearing. -/",
    "theorem a_day_is_shorter_than_three :",
    "    heardWithinADay.all (fun d => summonsDaysBefore.all (fun s => decide (d < s))) = true := by",
    "  decide",
    "",
    "/-- Article 255 names the bodies of articles 222 to 244-21 and 244-24; article 244-22 is between. -/",
    "theorem audit_body_is_between :",
    "    auditBodyHears.all (fun a => protocolBodies.all (fun b => a != b) && decide (2442100 < a) && decide (a < 2442400)) = true := by",
    "  decide",
    "",
    "/-- The parking inspector hears parts 1, 3 and 7 of article 122; the appeal rule names 1, 3 and 6. -/",
    "theorem parking_parts_differ :",
    "    parkingInspectorParts.filter (fun p => !parkingAppealParts.contains p) = [7] := by",
    "  decide",
    "",
    "/-- Article 221 names part three of article 181, which is excluded. -/",
    "theorem courts_name_an_excluded_part : excludedPartOf181.all (courtsPartsOf181.contains ·) = true := by",
    "  decide",
    "",
    "/-- Three repeated offences fined less than the first: articles 96-1 (twice) and 114. -/",
    "theorem repeat_is_fined_less :",
    "    architectRepeatFine.getLast? = some 1700 ∧ architectFirstFine.head? = some 2000 ∧",
    "      officialRepeatFine.getLast? = some 250 ∧ officialFirstFine.head? = some 500 ∧",
    "      boatRepeatFine = [20] ∧ boatFirstFine = [25] := by",
    "  decide",
    "",
    "/-- Article 218 gives the whole article 189-1 to the commissions; article 221 gives its part",
    "one to the courts, article 244-1 its part two to another body. -/",
    "theorem article_189_1_has_two_bodies_for_each_part : commissionHears1891 = [1890100] ∧ courtsHear1891 = [1] ∧ assayHears1891 = [2] := by",
    "  decide",
    "",
    "/-- Article 235 leaves out the reservists of both services; article 235-2 takes the reservists",
    "of the Security Service; article 235-3 speaks of persons liable for service only. -/",
    "theorem intelligence_reservists_are_left_out :",
    "    militaryOfficeExcept = [235] ∧ securityServiceTakes = [2350200] ∧ intelligenceServiceTakes = [2350300] := by",
    "  decide",
    "",
    "/-- Articles 300-1 and 300-2 use the same thirty days: one for paying, the other for enforcing. -/",
    "theorem thirty_days_for_two_things : roadFineTerm = transportFineTerm := by",
    "  decide",
    "",
    "/-- Articles 181-1 and 183 are given whole to the commissions and to the police; 183 also to a",
    "third body; 104-1 to the commissions and to the farm inspection. -/",
    "theorem whole_articles_given_twice :",
    "    commissionWholeArticles = policeWholeArticles ∧ rescueWholeArticles.all (commissionWholeArticles.contains ·) = true ∧",
    "      commissionHears1041.all (farmInspectionHears.contains ·) = true := by",
    "  decide",
    "",
    "/-- The farm inspection hears article 108, whose sanction has a ban on driving; each of its",
    "three ranks of officials is given a fine only. -/",
    "theorem driving_ban_no_official_may_impose :",
    "    tractorSanction.all (farmInspectionHears.contains ·) = true ∧ chiefInspectorMay ++ regionalInspectorsMay ++ inspectorsMay = [1, 2, 3] := by",
    "  decide",
    "",
    "/-- The range «124-1 – 126» of article 235-1 runs over the excluded article 124-2. -/",
    "theorem range_runs_over_an_excluded_article :",
    "    excludedInsideRange.all (fun a => trafficPoliceRange.head! < a && a < trafficPoliceRange.getLast!) = true := by",
    "  decide",
    "",
    "/-- Article 300-1 speaks of decisions under article 132-2, which article 14-3 does not name. -/",
    "theorem enforcement_names_an_article_outside_the_owners_list :",
    "    enforcementNames.all (fun a => !ownersLiableFor.contains a) = true := by",
    "  decide",
    "",
    "/-- Parts named by two or three bodies: part one of article 182, part eight of article 152-1,",
    "parts three and four of article 166-6, and article 116-2 whole and by part. -/",
    "theorem parts_given_twice :",
    "    commissionPartOf182 = policePartOf182 ∧ firstBodyPartOf1521 = parkingPartOf1521 ∧ parkingPartOf1521 = policePartOf1521 ∧",
    "      secondPartsOf1666.all (firstPartsOf1666.contains ·) = true ∧ waterTransportWhole = policePartOf1162 := by",
    "  decide",
    "",
    "/-- Article 255 lets the fire brigade draw up protocols on the three articles for which",
    "article 258 says no protocol is drawn up. -/",
    "theorem protocols_allowed_and_not_drawn_up : fireBrigadeProtocols = noProtocolFor := by",
    "  decide",
    "",
    "/-- The least fine of article 172-1-1 is above the ceiling of the body's highest official. -/",
    "theorem fine_floor_above_the_ceiling :",
    "    lrPlantBodyCeiling.all (fun c => lrPlantFine.all (fun f => decide (c < f))) = true := by",
    "  decide",
    "",
    "/-- The labour-safety body may fine up to 100; article 47 fines officials from 200. -/",
    "theorem labour_body_cannot_fine_officials :",
    "    lrLabourBodyCeiling.all (fun c => lrSubsoilFineOnOfficials.all (fun f => decide (c < f))) = true := by",
    "  decide",
    "",
    "/-- Two months from commission in general; three months from discovery for article 204-2,",
    "which part one does not except. -/",
    "theorem two_terms_for_article_204_2 :",
    "    (lrGeneralTermMonths.zip lrBorderTermMonths).all (fun p => decide (p.1 < p.2)) = true ∧ lrBorderServiceHears = [2040200] := by",
    "  decide",
    "",
    "/-- «Транспортні засоби» is defined for a list of articles that leaves out article 130. -/",
    "theorem vehicles_defined_without_article_130 :",
    "    lrVehiclesUsedIn.all (fun a => !lrVehiclesDefinedFor.contains a) = true := by",
    "  decide",
    "",
    "/-- The same decision is sent within fifteen days and within three. -/",
    "theorem two_terms_for_sending :",
    "    (lrDecisionSentWithinDaysToo.zip lrDecisionSentWithinDays).all (fun p => decide (p.1 < p.2)) = true := by",
    "  decide",
    "",
    "/-- Wordings of the linear read of the whole Code. -/",
    "theorem linear_read_wordings :",
    "    lrDiscountBankingDays = lrDiscountDays ∧ lrLicenceSeizedFor = [3] ∧ lrLicenceTermCalled = [1] ∧ lrWarningOnTheSpot = lrArticle116Sanction ∧",
    "      lrInspectorFirstList = [87] ∧ lrInspectorSecondList = [89] := by",
    "  decide",
    "",
]


ANCHOR_RE = re.compile(r'^<a id="n(\d+)"></a>\s*$')
INNER_RE = re.compile(r"\[([^\]]*)\]\(#n(\d+)\)")
STRUCK_NOTE_RE = re.compile(r"^> \{Стат(?:тю|ті|тя) (\d+(?:\s*-\s*\d+)*) (?:виключено|втратила чинність)")
STRUCK_TITLE_RE = re.compile(r"виключено|втратил[аи] чинність")
ARTICLE_IN_TEXT_RE = re.compile(r"стат\S+ (\d+(?:-\d+)*)")
BARE_RE = re.compile(r"^\d+(?:-\d+)*$")
PART_WORD_RE = re.compile(r"^(?:частин|пункт|підпункт|абзац|реченн)")
PART_NAMED_RE = re.compile(r"частин\S* ([а-яіїєґ']+)")
PART_AT_RE = re.compile(r"^(\d+)\\?\. ")
POINT_LABEL_RE = re.compile(r"^(\d+(?:-\d+)?)\\?\) ")
POINT_AT_RE = re.compile(r"^(?:\d+(?:-\d+)?\\?\)|[а-яіїєґ](?:-\d+)?\\?\)|\\?- |\*\*примітк|примітк)", re.I)
ORDINALS = {
    "перш": 1, "друг": 2, "трет": 3, "четверт": 4, "п'ят": 5, "шост": 6, "сьом": 7, "восьм": 8,
    "дев'ят": 9, "десят": 10, "одинадцят": 11, "дванадцят": 12, "тринадцят": 13, "чотирнадцят": 14,
    "п'ятнадцят": 15, "шістнадцят": 16, "сімнадцят": 17, "вісімнадцят": 18, "дев'ятнадцят": 19, "двадцят": 20,
}


def ordinal_of(word: str) -> int | None:
    for stem in sorted(ORDINALS, key=len, reverse=True):
        if word.startswith(stem) and len(word) - len(stem) <= 3:
            return ORDINALS[stem]
    return None


def lowered(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").replace("ʼ", "'").replace("`", "'").replace("\\", "")
    return re.sub(r"\s+", " ", text).strip().lower()


def split_token(token: str, known: set) -> tuple | None:
    """«41-1» is an article, «39-41» is a run of articles: the headings decide. None: neither."""
    whole = tuple(int(piece) for piece in token.split("-"))
    if whole in known:
        return whole, whole
    runs = [(whole[:cut], whole[cut:]) for cut in range(1, len(whole))]
    runs = [(a, b) for a, b in runs if a in known and b in known and a < b]
    if len(runs) == 1:
        return runs[0]
    return None


def walk_references(lines: list[str], title_on_next_line: bool, body_notes: frozenset = frozenset()) -> dict:
    """Every link of the text to an anchor of the same text: the article and the part its words
    name, and the article and the part its anchor stands in.

    A part is the number a paragraph starts with («2. …»). In an article that numbers no
    paragraph, it is the count of paragraphs, without the points of a list and without notes."""
    headings: list[dict] = []
    anchors: dict[int, dict] = {}
    links: list[dict] = []
    struck_notes: set = set()
    article: dict | None = None
    seen: dict = defaultdict(int)
    pending: list[int] = []
    skip_title = False
    struck_block = False
    self_refs: list[dict] = []
    duplicates: list[dict] = []
    for line_no, line in enumerate(lines, 1):
        opening = "/\\*" in line
        closing = "\\*/" in line
        inside = struck_block or opening
        struck_block = inside and not closing
        anchor = ANCHOR_RE.match(line)
        if anchor:
            pending.append(int(anchor.group(1)))
            continue
        if not line.strip():
            continue
        heading = HEADING_RE.match(line)
        note = line.lstrip().startswith(">") and line_no not in body_notes
        text = line.lstrip("> ") if line_no in body_notes else line
        if heading:
            key = parse_key(heading.group(1))
            seen[key] += 1
            title = heading.group(2).strip()
            article = {
                "key": key, "code": code_of(key), "line": line_no, "headingOrdinal": seen[key],
                "excluded": bool(STRUCK_TITLE_RE.search(title.lower())),
                "numbered": False, "paragraphs": 0, "part": 0, "anchors": [],
                "points": defaultdict(set), "pending": [], "list": set(),
            }
            headings.append(article)
            skip_title = title_on_next_line and not title
            if title and not title_on_next_line:
                article["paragraphs"] = 1
                article["part"] = 1
        elif SECTION_RE.match(line):
            article = None
        struck = STRUCK_NOTE_RE.match(line)
        if struck:
            struck_notes.add(parse_key(struck.group(1)))
        if article is not None and not heading and not note and not inside:
            if skip_title:
                skip_title = False
            else:
                numbered = PART_AT_RE.match(text)
                if numbered:
                    article["numbered"] = True
                    article["part"] = int(numbered.group(1))
                elif not POINT_AT_RE.match(lowered(text)):
                    article["paragraphs"] += 1
                    if not article["numbered"]:
                        article["part"] = article["paragraphs"]
                label = POINT_LABEL_RE.match(text)
                if label and label.group(1) == "1":
                    article["list"] = set()
                if label:
                    if label.group(1) in article["list"]:
                        duplicates.append({"line": line_no, "article": article["code"], "part": article["part"], "point": label.group(1)})
                    article["points"][article["part"]].add(label.group(1))
                    article["list"].add(label.group(1))
                article["pending"].append((line_no, article["part"], lowered(INNER_RE.sub(r"\1", text))))
        for number in pending:
            if number in anchors:
                raise ParseError(f"line {line_no}: anchor n{number} twice")
            anchors[number] = {
                "line": line_no,
                "code": article["code"] if article else 0,
                "kind": "heading" if heading else "note" if note else "body",
                "struck": code_of(parse_key(struck.group(1))) if struck else 0,
                "part": article["part"] if article and not note else 0,
                "article": article,
            }
        pending = []
        if note or heading or inside:
            continue
        for found in INNER_RE.finditer(line):
            links.append({"line": line_no, "from": article["code"] if article else 0, "text": found.group(1), "anchor": int(found.group(2))})
    in_force = {h["key"] for h in headings if not h["excluded"]}
    known = {h["key"] for h in headings}
    references = [reference_of(link, anchors, known, in_force, struck_notes) for link in links]
    by_key = {h["key"]: h for h in headings if not h["excluded"]}
    for h in headings:
        for line_no, part, text in h["pending"]:
            if h["numbered"]:
                self_refs.extend(self_references(h, line_no, part, text))
            self_refs.extend(cross_references(h, line_no, text, by_key))
    for h in headings:
        h["parts"] = sorted(k for k in h["points"] if k) if h["numbered"] else []
        del h["anchors"], h["part"], h["points"], h["pending"], h["list"]
    return {
        "headings": headings, "struckNotes": sorted(code_of(k) for k in struck_notes),
        "references": references, "selfReferences": self_refs, "duplicatePoints": duplicates,
    }


ORD = "(?:" + "|".join(sorted(ORDINALS, key=len, reverse=True)) + r")[а-яіїєґ']{0,3}"
SELF_PARTS_RE = re.compile(r"частин[а-яіїє]* ((?:" + ORD + r"(?:, | і | та | або | - )?)+) цієї статті")
SELF_POINTS_RE = re.compile(r"пункт[а-яіїє]* ((?:\d+(?:-\d+)?(?:, | і | та | або | - )?)+) (?:частини (" + ORD + r") цієї статті|цієї частини)")


def self_references(article: dict, line_no: int, part: int, text: str) -> list[dict]:
    """«частиною другою цієї статті», «пунктом 2 частини першої цієї статті», «пунктами 1, 4 цієї
    частини»: does the article have that part, does the part have that point."""
    found: list[dict] = []
    parts = {k for k in article["points"] if k} | {p for _, p, _ in article["pending"] if p}
    for match in SELF_PARTS_RE.finditer(text):
        for word in re.split(r", | і | та | або | - ", match.group(1).strip()):
            number = ordinal_of(word)
            found.append({"line": line_no, "article": article["code"], "kind": "part", "part": number or 0,
                          "point": "", "exists": bool(number) and number in parts})
    for match in SELF_POINTS_RE.finditer(text):
        target = ordinal_of(match.group(2)) if match.group(2) else part
        labels = article["points"].get(target or 0, set())
        for piece in re.split(r", | і | та | або ", match.group(1).strip()):
            for label in resolve_labels(piece.strip(), labels):
                found.append({"line": line_no, "article": article["code"], "kind": "point", "part": target or 0,
                              "point": label, "exists": label in labels})
    return found


CROSS_PARTS_RE = re.compile(r"частин[а-яіїє]* ((?:" + ORD + r"(?:, | і | та | або | - )?)+) статті (\d+(?:-\d+)*) цього кодексу")
CROSS_POINTS_RE = re.compile(r"пункт[а-яіїє]* ((?:\d+(?:-\d+)?(?:, | і | та | або | - )?)+) частини (" + ORD + r") статті (\d+(?:-\d+)*) цього кодексу")


def cross_references(article: dict, line_no: int, text: str, by_key: dict) -> list[dict]:
    """«частиною третьою статті 545 цього Кодексу», «пунктом 5 частини шостої статті 100 цього
    Кодексу»: does the article named have that part, does the part have that point. Only for
    an article in force that numbers its parts."""
    found: list[dict] = []
    for match in CROSS_PARTS_RE.finditer(text):
        target = by_key.get(tuple(int(piece) for piece in match.group(2).split("-")))
        if not target or not target["numbered"]:
            continue
        parts = {k for k in target["points"] if k} | {p for _, p, _ in target["pending"] if p}
        for word in re.split(r", | і | та | або | - ", match.group(1).strip()):
            number = ordinal_of(word)
            found.append({"line": line_no, "article": article["code"], "kind": "crossPart", "part": number or 0,
                          "point": "", "exists": bool(number) and number in parts})
    for match in CROSS_POINTS_RE.finditer(text):
        target = by_key.get(tuple(int(piece) for piece in match.group(3).split("-")))
        if not target or not target["numbered"]:
            continue
        number = ordinal_of(match.group(2)) or 0
        labels = target["points"].get(number, set())
        for piece in re.split(r", | і | та | або ", match.group(1).strip()):
            for label in resolve_labels(piece.strip(), labels):
                found.append({"line": line_no, "article": article["code"], "kind": "crossPoint", "part": number,
                              "point": label, "exists": label in labels})
    return found


def resolve_labels(piece: str, labels: set) -> list[str]:
    """«4-1» is a point if the part has it; otherwise «1-3» is a run and its two ends are checked."""
    piece = piece.replace(" - ", "-")
    if piece in labels or "-" not in piece:
        return [piece]
    ends = piece.split("-")
    if len(ends) == 2 and int(ends[0]) < int(ends[1]):
        return ends
    return [piece]


def reference_of(link: dict, anchors: dict, known: set, in_force: set, struck_notes: set) -> dict:
    plain = lowered(link["text"])
    at = anchors.get(link["anchor"])
    record = {
        "line": link["line"], "from": link["from"], "text": link["text"], "anchor": link["anchor"],
        "kind": "other", "named": 0, "namedHigh": 0, "state": "none",
        "anchorLine": at["line"] if at else 0, "anchorAt": at["code"] if at else 0,
        "anchorKind": at["kind"] if at else "missing", "anchorStruck": at["struck"] if at else 0,
        "partNamed": 0, "partAt": at["part"] if at else 0,
        "partsNumbered": bool(at and at["article"] and at["article"]["numbered"]),
    }
    token = None
    in_text = ARTICLE_IN_TEXT_RE.findall(plain.replace(" - ", "-"))
    bare = plain.replace(" ", "")
    if len(in_text) == 1:
        record["kind"], token = "article", in_text[0]
    elif len(in_text) > 1:
        record["kind"] = "several"
    elif BARE_RE.match(bare):
        if at and (at["kind"] == "heading" or at["struck"]):
            record["kind"], token = "bareArticle", bare
        else:
            record["kind"] = "point"
    elif PART_WORD_RE.match(plain):
        record["kind"] = "part"
    if token is not None:
        whole = tuple(int(piece) for piece in token.split("-"))
        run = split_token(token, known | struck_notes)
        lo, hi = run if run else (whole, whole)
        if len(lo) > 3 or len(hi) > 3:
            raise ParseError(f"line {link['line']}: article token {token}")
        record["named"], record["namedHigh"] = code_of(lo), code_of(hi)
        states = ["inForce" if k in in_force else "excluded" if (k in known or k in struck_notes) else "absent" for k in (lo, hi)]
        record["state"] = states[0] if states[0] != "inForce" else states[1]
    named_parts = PART_NAMED_RE.findall(plain)
    before_article = plain.split("стат")[0]
    if len(named_parts) == 1 and plain.startswith("частин") and not re.search(r"\d| - |,| і | та ", before_article):
        record["partNamed"] = ordinal_of(named_parts[0]) or 0
    return record


def reference_tallies(references: list[dict], self_refs: list[dict], duplicates: list[dict]) -> dict:
    by_kind: dict[str, int] = defaultdict(int)
    for r in references:
        by_kind[r["kind"]] += 1
    numbered = [r for r in references if r["kind"] in ("article", "bareArticle")]
    return {
        "byKind": dict(sorted(by_kind.items())),
        "notInForce": [[r["line"], r["named"] if r["named"] == r["namedHigh"] or r["state"] != "inForce" else r["namedHigh"]] for r in numbered if r["state"] != "inForce"],
        "anchorMissing": [r["line"] for r in references if r["anchorKind"] == "missing"],
        "anchorElsewhere": [[r["line"], r["named"], r["anchorAt"]] for r in numbered
                            if r["state"] == "inForce" and r["anchorKind"] != "missing" and r["anchorAt"] != r["named"]],
        "partElsewhere": [[r["line"], r["partNamed"], r["partAt"]] for r in references
                          if r["partNamed"] and r["partAt"] and r["anchorKind"] == "body" and r["partNamed"] != r["partAt"]
                          and r["kind"] in ("part", "article") and (r["kind"] == "part" or r["anchorAt"] == r["named"])],
        "selfChecked": len(self_refs),
        "selfMissing": [[r["line"], r["part"], r["point"]] for r in self_refs if not r["exists"]],
        "duplicatePoints": [[r["line"], r["point"]] for r in duplicates],
    }


class ParseError(ValueError):
    pass


def parse_key(raw: str) -> tuple[int, ...]:
    parts = tuple(int(piece) for piece in re.split(r"\s*-\s*", raw) if piece)
    if not parts or len(parts) > 3 or any(part <= 0 for part in parts):
        raise ParseError(f"article key: {raw}")
    return parts


def code_of(key: tuple[int, ...]) -> int:
    a = key[0]
    b = key[1] if len(key) > 1 else 0
    c = key[2] if len(key) > 2 else 0
    if b >= 100 or c >= 100:
        raise ParseError(f"article key does not fit the code: {key}")
    return a * 10000 + b * 100 + c


def soften(line: str) -> str:
    text = (
        line.replace("’", "'")
        .replace("‘", "'")
        .replace("ʼ", "'")
        .replace("`", "'")
    )
    text = LINK_RE.sub(r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("\\", "")
    text = text.lower()
    text = re.sub(r"[^0-9a-zа-яіїєґ'\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def git_head(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number_pins(lines: list[str]) -> list[dict]:
    """Pinned wordings: the softened line must match, and the words it captures must be the pinned ones."""
    found: list[dict] = []
    for line_no, name, wording, words, values in PINS:
        soft = soften(lines[line_no - 1])
        match = re.search(wording, soft)
        if not match:
            raise ParseError(f"line {line_no}: {name} is worded differently: {soft}")
        if list(match.groups()) != list(words):
            raise ParseError(f"line {line_no}: {name} captured {match.groups()}")
        found.append({"line": line_no, "name": name, "words": list(words), "values": list(values)})
    return found


def check_guards(lines: list[str]) -> list[dict]:
    """A wording that must stand on exactly the pinned lines of the text, notes aside."""
    found: list[dict] = []
    for name, wording, expected in GUARDS:
        hits = [n for n, line in enumerate(lines, 1) if not line.lstrip().startswith(">") and re.search(wording, soften(line))]
        if hits != list(expected):
            raise ParseError(f"guard {name}: lines {hits}")
        found.append({"name": name, "lines": hits})
    return found


def check_blocks(lines: list[str]) -> list[dict]:
    """The body lines between two lines of the text, notes and anchors aside, are exactly the pinned ones."""
    found: list[dict] = []
    for name, first, last, expected in globals().get("BLOCKS", []):
        hits = [
            n for n in range(first, last + 1)
            if lines[n - 1].strip() and not lines[n - 1].lstrip().startswith(">") and not ANCHOR_RE.match(lines[n - 1])
        ]
        if hits != list(expected):
            raise ParseError(f"block {name}: lines {hits}")
        found.append({"name": name, "lines": hits})
    return found


def tallies(data: dict) -> dict:
    return reference_tallies(data["references"], data["selfReferences"], data["duplicatePoints"])


def check_corpus(data: dict) -> None:
    if data["counts"] != EXPECTED_COUNTS:
        raise ParseError(f"counts changed: {data['counts']}")
    if data["tallies"] != EXPECTED_TALLIES:
        raise ParseError(f"tallies changed: {data['tallies']}")


def self_test() -> None:
    known = {(41,), (41, 1), (39,)}
    assert split_token("41-1", known) == ((41, 1), (41, 1))
    assert split_token("39-41", known) == ((39,), (41,))
    assert split_token("7-9", known) is None
    assert ordinal_of("третьою") == 3 and ordinal_of("дванадцятій") == 12 and ordinal_of("цієї") is None
    text = [
        "###### Стаття 1. Перша",
        '<a id="n1"></a>',
        "1\\. Частина перша.",
        '<a id="n2"></a>',
        "2\\. Частина друга, [частиною першою](#n2) цієї статті, [статті 3](#n9), пунктом 2 частини першої цієї статті.",
        '<a id="n9"></a>',
        "> {Статтю 3 виключено на підставі Закону}",
    ]
    walked = walk_references(text, True)
    first, second = walked["references"]
    assert (first["partNamed"], first["partAt"]) == (1, 2)
    assert (second["named"], second["state"], second["anchorStruck"]) == (30000, "excluded", 30000)
    assert [(r["kind"], r["exists"]) for r in walked["selfReferences"]] == [("part", True), ("part", True), ("point", False)]


STATE = {"inForce": "inForce", "excluded": "excluded", "absent": "absent", "none": "none"}


def lean_bool(value: bool) -> str:
    return "true" if value else "false"


def lean_list(values: list) -> str:
    return "[" + ", ".join(str(v) for v in values) + "]"


def lean_pairs(values: list) -> str:
    return "[" + ", ".join("(" + ", ".join(str(x) for x in v) + ")" for v in values) + "]"


def emit_lean(data: dict) -> str:
    t = data["tallies"]
    missing = [[line, part] for line, part, _ in t["selfMissing"]]
    lines = [
        f"import {LIB}.Basic",
        "",
        "set_option maxHeartbeats 0",
        "set_option maxRecDepth 100000",
        "",
        f"namespace {LIB}.Generated",
        "",
        f"open {LIB}",
        "",
        f"/- Corpus commit `{data['corpusCommit']}`. -/",
        "",
        "/-- Every link of the text to an anchor of the same text. `named`: the article the words of",
        "the link name (its code; 0 if they name none). `anchorAt`: the article the anchor stands",
        "in. `partNamed`, `partAt`: the part the words name and the part the anchor stands in. -/",
        "def references : List Ref := [",
        *[
            f"  {{ line := {r['line']}, source := {r['from']}, kind := .{r['kind']}, named := {r['named']}, "
            f"state := .{r['state']}, anchorAt := {r['anchorAt']}, anchorBody := {lean_bool(r['anchorKind'] == 'body')}, "
            f"partNamed := {r['partNamed']}, partAt := {r['partAt']}, counted := {lean_bool(not r['partsNumbered'])} }},"
            for r in data["references"]
        ],
        "]",
        "",
        "/-- Every «частиною … цієї статті», «пунктом … частини … цієї статті», «пунктом … цієї",
        "частини», and the same about another article («… статті N цього Кодексу», `other`), where",
        "the article spoken of numbers its parts: does the part, or the point, exist. -/",
        "def selfReferences : List SelfRef := [",
        *[
            f"  {{ line := {r['line']}, article := {r['article']}, part := {r['part']}, point := {lean_bool(r['kind'] in ('point', 'crossPoint'))}, other := {lean_bool(r['kind'].startswith('cross'))}, "
            f"found := {lean_bool(r['exists'])} }},"
            for r in data["selfReferences"]
        ],
        "]",
        "",
        "/-- Lines where a part has a second point with a number it already has. -/",
        f"def duplicatePoints : List Nat := {lean_list([line for line, _ in t['duplicatePoints']])}",
        "",
        *[
            x
            for pin in data["pins"]
            for x in (f"/-- Line {pin['line']}: {' / '.join(pin['words'])}. -/", f"def {pin['name']} : List Nat := {lean_list(pin['values'])}")
        ],
        *([""] if data["pins"] else []),
        f"theorem reference_count : references.length = {len(data['references'])} := rfl",
        f"theorem self_reference_count : selfReferences.length = {len(data['selfReferences'])} := rfl",
        "",
        "/-- Links whose words name an article that is not in force: the line and the article. -/",
        "theorem named_articles_not_in_force :",
        "    (references.filter (·.namesDead)).map (fun r => (r.line, r.named)) =",
        f"      {lean_pairs(t['notInForce'])} := by",
        "  decide",
        "",
        "/-- Links whose words name an article in force while the anchor stands in another article. -/",
        "theorem anchors_in_another_article :",
        "    (references.filter (·.anchorElsewhere)).map (fun r => (r.line, r.named, r.anchorAt)) =",
        f"      {lean_pairs(t['anchorElsewhere'])} := by",
        "  decide",
        "",
        "/-- Links whose words name one part while the anchor stands in another: the line, the part",
        "named, the part the anchor stands in. Only articles that number their parts. -/",
        "theorem parts_elsewhere :",
        "    ((references.filter (fun r => r.partElsewhere && !r.counted)).map (fun r => (r.line, r.partNamed, r.partAt))) =",
        f"      {lean_pairs([x for x, r in zip(t['partElsewhere'], data['partElsewhereCounted']) if not r])} := by",
        "  decide",
        "",
        "/-- The same for articles that do not number their parts, where a part is a count of paragraphs. -/",
        "theorem parts_elsewhere_by_count :",
        "    ((references.filter (fun r => r.partElsewhere && r.counted)).length) =",
        f"      {sum(1 for r in data['partElsewhereCounted'] if r)} := by",
        "  decide",
        "",
        "/-- Self-references to a part or a point the article does not have: the line and the part. -/",
        "theorem self_references_missing :",
        "    (selfReferences.filter (fun r => !r.found)).map (fun r => (r.line, r.part)) =",
        f"      {lean_pairs(missing)} := by",
        "  decide",
        "",
        *EXTRA_LEAN,
        f"end {LIB}.Generated",
        "",
    ]
    return "\n".join(lines)


def build(corpus: Path, skeleton: Path) -> dict:
    self_test()
    if git_head(corpus) != CORPUS_COMMIT:
        raise SystemExit("source-of-truth HEAD is not the pinned commit")
    if git_head(skeleton) != SKELETON_COMMIT:
        raise SystemExit("skeleton HEAD is not the pinned commit")
    act = corpus / "acts" / ACT_DIR
    meta = json.loads((act / "meta.json").read_text(encoding="utf-8"))
    if sha256(act / "source.htm") != SOURCE_SHA256 or meta["sha256"] != SOURCE_SHA256:
        raise SystemExit("source.htm hash does not match the pin")
    if meta["nreg"] != NREG or meta["edition_date"] != EDITION_DATE:
        raise SystemExit("meta.json does not match the pin")
    text_path = act / "text.md"
    lines = text_path.read_text(encoding="utf-8").splitlines()
    parsed = walk_references(lines, TITLE_ON_NEXT_LINE, BODY_NOTES)
    if len(parsed["headings"]) != EXPECTED_ARTICLES:
        raise ParseError(f"heading count {len(parsed['headings'])}")
    check_headings_against_skeleton(parsed["headings"], skeleton)
    for r in parsed["references"]:
        del r["text"]
    data = {
        "corpusCommit": CORPUS_COMMIT,
        "skeletonCommit": SKELETON_COMMIT,
        "nreg": NREG,
        "editionDate": EDITION_DATE,
        "sourceSha256": SOURCE_SHA256,
        "textSha256": sha256(text_path),
        "articleCount": len(parsed["headings"]),
        "struckNotes": parsed["struckNotes"],
        "references": parsed["references"],
        "selfReferences": parsed["selfReferences"],
        "duplicatePoints": parsed["duplicatePoints"],
        "pins": number_pins(lines),
        "guards": check_guards(lines),
        "blocks": check_blocks(lines),
    }
    data["counts"] = {
        "reference": len(data["references"]),
        "selfReference": len(data["selfReferences"]),
        "pin": len(data["pins"]),
    }
    data["tallies"] = tallies(data)
    by_line = defaultdict(list)
    for r in data["references"]:
        by_line[r["line"]].append(r)
    data["partElsewhereCounted"] = [
        next(not r["partsNumbered"] for r in by_line[line] if r["partNamed"] == named and r["partAt"] == at)
        for line, named, at in data["tallies"]["partElsewhere"]
    ]
    check_corpus(data)
    return data


def check_headings_against_skeleton(headings: list[dict], skeleton: Path) -> None:
    """The headings of the text are the articles of the skeleton, in order, with the same codes."""
    saved = json.loads((skeleton / "data" / "skeleton.json").read_text(encoding="utf-8"))
    act = next(item for item in saved["acts"] if item["slug"] == SKELETON_SLUG)
    if act["lean"] != SKELETON_LEAN or [a["code"] for a in act["articles"]] != [h["code"] for h in headings]:
        raise ParseError("the headings are not the articles of the skeleton")


def write_outputs(data: dict) -> None:
    data_path = ROOT / "data" / "references.json"
    lean_path = ROOT / LIB / "Generated.lean"
    data_path.parent.mkdir(parents=True, exist_ok=True)
    data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lean_path.write_text(emit_lean(data), encoding="utf-8")


def main() -> None:
    corpus = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CORPUS
    skeleton = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_SKELETON
    data = build(corpus, skeleton)
    write_outputs(data)
    print(data["counts"])
    print(data["tallies"])


if __name__ == "__main__":
    main()
