import re
import unicodedata
from typing import Dict, Union, List, Pattern

# -----------------------------------------------------------------------------
# Basic clean up patterns
# -----------------------------------------------------------------------------

DASH_VARIANTS = [
    "\u2010",  # Hyphen (‐)
    "\u2011",  # Non-breaking hyphen (‑)
    "\u2012",  # Figure dash (‒)
    "\u2013",  # En dash (–)
    "\u2014",  # Em dash (—)
    "\u2015",  # Horizontal bar (―)
    "\u2212",  # Minus sign (−)
    "\uFE58",  # Small em dash (﹘)
    "\uFE63",  # Small hyphen-minus (﹣)
    "\uFF0D"  # Full-width hyphen-minus (－)
]
DASH_PATTERN = "[" + "".join(DASH_VARIANTS) + "]"
DASH_RE = re.compile(DASH_PATTERN)

FRACTION_SLASH_RE = re.compile(r"⁄", re.IGNORECASE)

MATHS_REPLACEMENTS = [
    (re.compile(r'(≤|⩽)', re.IGNORECASE), '<='),
    (re.compile(r"(≥|⩾)", re.IGNORECASE), '>='),
    (re.compile(r'(×|∗|⁎|•|⋅|·|∙|･|･)', re.IGNORECASE), '.'),
    (re.compile(r'(“|”)', re.IGNORECASE), '"'),
    (re.compile("(‘|’)", re.IGNORECASE), "'"),
    (re.compile(r'(±|∓)', re.IGNORECASE), '+/-'),

]

THOUSAND_COMMA_RE = re.compile(r'\b\d{1,3}(?:,\d{3})+\b')
def remove_commas_in_numbers(text: str) -> str:
    return THOUSAND_COMMA_RE.sub(lambda m: m.group(0).replace(',', ''), text)

FRACTION_REPLACEMENTS = {
    '½': '1/2',
    '¼': '1/4',
    '¾': '3/4',
    '⅓': '1/3',
    '⅔': '2/3',
    '⅛': '1/8',
    '⅜': '3/8',
    '⅝': '5/8',
    '⅞': '7/8',
}

def normalise_spacing(text: str) -> str:
    # Normalize spaces inside brackets
    text = re.sub(r'\(\s+', '(', text)
    text = re.sub(r'\s+\)', ')', text)
    text = re.sub(r'\[\s+', '[', text)
    text = re.sub(r'\s+\]', ']', text)

    # Normalize spaces around periods (but not at sentence ends)
    text = re.sub(r'\s*\.\s*', '.', text)  # replaces spaces around .

    return text


def normalise_unit_errors(text: str) -> str:
    # Fix microgram spacing: "μ g" or "µ g" → "μg"
    text = re.sub(r'([μµ])\s+g', r'\1g', text, flags=re.IGNORECASE)

    # Fix spacing around /hr, /kg, /min etc. → merge with unit prefix
    text = re.sub(r'([mMlL])\s*/\s*(hr|kg|min|day)', r'\1/\2', text)

    # Also clean up sequences like ml /min /kg → ml/min/kg
    text = re.sub(r'\s*/\s*', '/', text)

    # Remove extra spaces around '='
    text = re.sub(r'\s*=\s*', '=', text)

    # ranges followed by hours
    text = re.sub(r'(?<=\d)-\d+(\.\d+)?\s+h\b', lambda m: m.group(0).replace(' ', ''), text)

    return text


def normalise_text(text: str) -> str:
    """
    Preprocesses the input text by applying normalization of dashes,
    fraction slashes, mathematical symbols, quotes, Unicode quirks,
    and removing commas in thousand-style numbers.
    """
    text = unicodedata.normalize('NFKC', text)
    text = text.replace('\xa0', ' ').replace('\u2009', ' ').replace('\u202f', ' ').replace('\u200b', '')
    text = text.replace('\n', ' ').replace('\r', ' ')
    text = FRACTION_SLASH_RE.sub("/", text)
    text = DASH_RE.sub("-", text)

    for pattern, replacement in MATHS_REPLACEMENTS:
        text = pattern.sub(replacement, text)

    for symbol, replacement in FRACTION_REPLACEMENTS.items():
        text = text.replace(symbol, replacement)

    # Remove commas from thousand-style numbers
    text = remove_commas_in_numbers(text)

    # Normalise multiple spaces to one
    text = re.sub(r'\s{2,}', ' ', text)
    text = normalise_spacing(text)
    text = normalise_unit_errors(text)
    return text.strip()


MEASURE_PATTERNS = {

    "estimate_rse": (
        r"\bestimate\s*[\(\[]?rse\s*\(?%?\)?[\)\]]?"
    ),

    "geom_mean_CI": r"\b(geometric[-\s]*means?|geom[-\s]*means?|(geom|geo)\.\s*mean|g\s*means?|gmean|gm)"
                    r"\s*\(\d{2}%\s*(ci|confidence\s*interval)\)",

    "mean_sd": (
        r"\b(mean|arithmetic\s*mean|arithmean|average|am)\b"
        r"(?:\s*(?:±|\+/-|;|,)?\s*|\s*\(?\s*)"
        r"(standard\s*deviation|s\.?d\.?|sd)"
    ),

    "mean_se": (
        r"\b(mean|arithmetic\s*mean|arithmean|average)\s*"
        r"(\+/-|\+/?-|\u00B1|±)\s*"
        r"(standard[-\s]*error\b|s\.e\.m|\bsem\b|\bse\b|s\.e\.)"
    ),

    "mean_cv": (
        r"(\bmean[\s,]*[\(\[]\s*(%)?cv[\)\]]\b"
        r"|\bmean[\s,]*[\(\[]\s*(%)?cv\b"
        r"|\bmean[\s,]*(%)?cv(\s*(\()?%)?)"
    ),

    "med_range": (
        r"\bmedian\s*(?:\(|\[)?\s*range?"
    ),

    "mean": r"\b(arithmetic[-\s]*means?|arithmean|mean[-\s]*values?|means?|averages?)\b",

    "standard_deviation": r"(\+/-\s*)?(\bstandard[-\s]*deviation\b|s\.d\.|\bsd\b)",

    "standard_error%": r"%?\s*(\bstandard[-\s]*error\b|s\.e\.m|\bsem\b|\bsee\b|\bse\b|\b\s*se\b|s\.e\.)\s*%?",

    "standard_error": r"\bstandard[-\s]*error\b|s\.e\.m|\bsem\b|\bsee\b|\bse\b|\b\s*se\b|s\.e\.",

    "rse": (
        r"(?:"
        r"%\s*rse\b"
        r"|\brse[,\s]*[\(\[]?\s*%"
        r"|r\.s\.e(?:\.)?\s*[\(\[]?\s*%"
        r"|(relative|rel)[.\s]*(standard\s*error|se|s\.e\.)\s*[\(\[]?\s*%"
        r"|(relative|rel)[.\s]*(standard\s*error|se|s\.e\.)"
        r"|r\.s\.e"
        r"|\brse\b"
        r")"
    ),

    "median": (
        r"\bmedian\b"
        r"|\bmed\b"
    ),

    "range": (
        r"(?<!dose\s)\brange\b(?![-\s]*(of\s)?doses?)"
        r"|\bmin\s*[,–-]\s*max\b"
        r"|minimum\s*[,–-]\s*maximum"
        r"|\brange\b"
        r"|\bmin\s*[,–-]\s*max\b"
    ),

    "geometric_mean": (r"("
                       r"\b(geometric|geom|geo)(\.)?[-\s]*means?\b"
                       r"|\bmean\s*geo\b"
                       r"|\bg\s*means?\b"
                       r"|\bgmean\b"
                       r"|\bgm\b"
                       r")"),

    "geometric_lsm": (r"\b("
                      r"(geometric|geom|geo)(\.)?[-\s]*(least[-\s]*squares(\s*means?)?|lsm|ls)"
                      r"|(gls|geom\.ls|ls)\s*means?"
                      r"|glsm)\b"),

    "typical_value": r"\btypical[-\s]*value\b|\btv\b(?![-\w])|t\.v\.",

    "interquartile_range": (
        r"\b(interquartile[-\s]*range|"
        r"25(th)?[-–][-\s]*75(th)?[-\s]*percentiles?"
        r"|iqr)\b"
    ),

    "%coefficient_of_variation": (
        r"(?<!\d)%\s*cv"
        r"|\bcv\s*(\()?%"
        r"|\bgeometric\s*cv(\s*(\()?%)?"
        r"|g\s*cv([,\s]*(\()?%)?"
    ),

    "coefficient_of_variation": (
        r"\bgeocv\b"
        r"|\bcv\b"
    ),

    "estimate": r"\b(?:estimate(?:d)?\s*values?|(parameter|population|nonmem|model|final)\s+estimates?|estimates?)\b",

    "conf_intervals": (r"\d{2}\s*%\s*(cis?|confidence\s*intervals?)|"
                       r"\d+(?:\.\d+)?th-\d+(?:\.\d+)?th\s*(cis?|confidence\s*intervals?)|"
                       r"\d+(?:\.\d+)?-\d+(?:\.\d+)?th"),

}

CENTRAL_ONLY = {
    "mean", "geometric_mean", "typical_value", "median",
    "estimate",
}
DEV_ONLY = {
    "standard_deviation",
    "standard_error", "standard_error%",
    "interquartile_range", "range",
    "coefficient_of_variation", "%coefficient_of_variation",
    "rse", "estimate_rse",
}

PAIRED_MAP = {
    "mean_sd":  ("mean", "standard_deviation"),
    "mean_se":  ("mean", "standard_error"),
    "mean_cv":  ("mean", "coefficient_of_variation"),
    "med_range": ("median", "range"),
    "geom_mean_CI": ("geometric_mean", "confidence_interval"),
}


HEADER_EXCLUSION_PATTERNS = {
    "n_sub_header": (
        r"^\s*(?:"
        r"(n°|number|no\.|n)(\s*of)?\s*(?:subjects?|participants?|patients?|animals?)(?:\s*enrolled)?"
        r"|(?:subjects?|participants?|patients?|animals?)\s*(n°|number|no\.|n)"
        r"|(?:subjects?|participants?|patients?)\s*enrolled"
        r"|subjects[\s,]*n"
        r"|study\s*size"
        r"|^\(?\s*n\s*\)?$"
        r"|\bno\."
        r")\s*$"
    ),
    "age_header": r"^\s*(ages|age)\s*$",
    "weight_header": r"^\s*(body[-\s]*(weight|wt)|weights?|bwt)\s*$",
    "dose_header": r"^\s*(doses?|dosage|dose\s*level|dose\s*(\()?mg/kg(\))?)\s*$",
    "units_header": r"^\s*units?\s*$",
    "day_header": r"^\s*days?\s*$",
    "ratios": (
        r"\b(geometric[-\s]*mean[-\s]*ratio|gmr|"
        r"ratio\s*of[-\s]*geometric[-\s]*means?|"
        r"ratios?)"
    ),
    "p_values": (
        r"p(\s*\d)?[-\s]*values?|power|f[-\s]*values?"
    ),
    "in_vitro": (
        r"\bin[-\s]*vitro\b"
    ),
    "pharmacodynamic": (
        r"("
        r"\bpharmacodynamic\b"
        r"|\bpd\s*parameters?\b"
        r"|^\s*pd\s*$"
        r")"
    ),
    "other": r"\bcriteria\b",
    # Inter-individual Variability (IIV)
    "iiv": (
        r"^\s*(?:"
        r"inter[-\s]*(subject|individual|occasion)[-\s]*(variance|variability|cv)(\s*ω2)?|"
        r"between[-\s]*(subject|individual|occasion)[-\s]*(variance|variability|cv\s*%|cv)|"
        r"inter[-\s]*(subject|individual|occasion)"
        r"iiv|bsv|ω2"
        r")\b"
    ),

    # Intra-individual Variability (WSV)
    "wsv": (
        r"^\s*(?:"
        r"intra[-\s]*(subject|individual|occasion)[-\s]*(variance|variability|cv)|"
        r"within[-\s]*(subject|individual|occasion)[-\s]*(variance|variability|cv)|"
        r"residual[-\s]*(variance|variability|cv)|"
        r"intra[-\s]*(subject|individual|occasion)"
        r"intra[-\s]*iv|"
        r"wsv|ε|ω"
        r")\b"
    ),
}

# Compile for efficiency
compiled_header_exclusion_patterns = {
    label: re.compile(pattern, flags=re.IGNORECASE)
    for label, pattern in HEADER_EXCLUSION_PATTERNS.items()
}

def _compile_header_patterns(raw: Dict[str, Union[str, tuple, list]]) -> Dict[str, List[re.Pattern]]:
    out: Dict[str, List[Pattern]] = {}
    for k, v in raw.items():
        pats = v if isinstance(v, (list, tuple)) else [v]
        out[k] = [re.compile(p, re.IGNORECASE) for p in pats]
    return out

COMPILED_HEADERS = _compile_header_patterns(HEADER_EXCLUSION_PATTERNS)

DISALLOWED_COL_HEADER_KEYS = {"n_sub_header", "day_header", "age_header", "weight_header", "dose_header", "units_header"}
DISALLOWED_ROW_HEADER_KEYS = {"n_sub_header", "day_header", "age_header", "weight_header", "dose_header", "units_header"}

N_SUB_PATTERNS = {
    "n=_sub": r"\bn\s*=\s*\d+\b",
    "n_numeric_sub": r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)\s+(patients?|subjects?|volunteers?|participants?|animals?)\b",
    "n_alpha_sub": r"\b\d+\s+(patients?|subjects?|volunteers?|participants?|animals?)\b"
}

compiled_n_sub_patterns = {
    label: re.compile(pattern, flags=re.IGNORECASE)
    for label, pattern in N_SUB_PATTERNS.items()
}

TEXT_NUMS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100
}

SAMPLE_TIME_PATTERNS = {
    "month": r"\b(\d{1,2}\s*months?|month\s*\d{1,2})\b",
    "week": r"\bweek\s*\d{1,2}\b",
    "day": r"\bday\s*\d{1,3}\b",
    "day-1": r"\bday\s*-\s*\d\b",
    "postnatal_day": r"\bpnd\s*\d{1,2}",
    "zero_hour": r"\bzero\s*(hours?|hrs?|h)\b",
}

compiled_sample_time_patterns = {
    label: re.compile(pattern, flags=re.IGNORECASE)
    for label, pattern in SAMPLE_TIME_PATTERNS.items()
}

SAMPLE_TYPE_PATTERNS = {
    "whole_blood": r"\bwhole\s*blood\b|\bblood\b(?!\s*(pressure|sugar|test|flow|volume))",
    "plasma": r"\bplasma\b|\bpl\b",
    "serum": r"\bserum\b",
    "csf": r"\bcerebrospinal\s*fluid\b|\bcsf\b",
    "urine": r"\burinary\b|\burine\b",
    "feces": r"\bfeces|faeces|feacal|fecel\b",
    "saliva": r"\bsalivary\b|\bsaliva\b",
    "sweat": r"\bsweat\b",
    "bile": r"\bbile\b",
    "sputum": r"\bsputum\b",
    "cornea": r"\bcornea\b",
    "brain": r"\bbrain\b",
    "spleen": r"\b(spleen|sp)\b",
    "liver": r"\bliver\b",
    "lung": r"\blung\b|\blung\s*tissue\b",
    "umbilical_vein": r"\bumbilical\s*vein\b",
    "synovial_fluid": r"\bsynovial\s*fluid\b|\bsynovial\s*lavage\s*fluid\b|\bsynovium\b",
    "eyelid": r"\beyelid\b",
    "interstitial_fluid": r"\binterstitial\s*fluid\b|\bisf\b",
    "conjunctiva": r"\bconjunctiva\b",
    "foetal_plasma": r"\bfoetal\s*plasma\b",
    "kidney": r"\bkidneys?\b",
    "heart": r"\bheart\b",
    "perilymph": r"\bperilymph\b",
    "lymphatic_fluid": r"\blymphatic\s*fluid\b",
    "ileum": r"\bileum\b",
    "thymus": r"\bthymus\b",
    "thyroid": r"\bthyroid\b",
    "ovaries": r"\bovaries\b",
    "bone": r"\bbone\b",
    "bone_marrow": r"\bbone\s*marrow\b",
    "adipose": r"\badipose\b",
    "aqeuous_humor": r"aqueous\s*humor",
    "synovial": r"\bsynovial(\s*fluid)?\b",
    "tumour": r"\b(tumour|tumor)\b",
    "vaginal_secretions": r"\bvaginal\s*secretions\b",
    "rectal_secretions": r"\brectal\s*secretions\b",
    "breast_milk": r"\bbreast\s*milk|milk\b",
    "colon": r"\bcolon\b",
    "intestine": r"\bintestine\b",
    "jejunum": r"\bjejunum\b",
    "exhaled_breath_condensate": r"\b(exhaled\s*breath\s*condensate|ebc)\b",
    "skin": r"\bskin\b",
    "retina": r"\bretina\b",
    "testis": r"\btestis\b",
    "peripheral_blood_mononuclear_cells": r"\b(pbmc|peripheral\s*blood\s*mononuclear\s*cells)\b",
    "ultafiltrate": r"\bultrafiltrate\b",
    "pulmonary_epithelial_lining_fluid": r"\b(pulmonary\s*epithelial\s*lining\s*fluid|pelf)",
    "tissue": r"\btissue\b",
    "secretion": r"\bsecretion\b",
}

compiled_sample_type_patterns = {
    label: re.compile(pattern, flags=re.IGNORECASE)
    for label, pattern in SAMPLE_TYPE_PATTERNS.items()
}

AGE_PATTERNS = {
    "age_range": (
        # e.g. 2-12 years, 18 to 64 yrs
        r"\b\d{1,2}\s*(?:to|–|-)\s*\d{1,2}\s*(?:years?|yrs?|months?|mos?|weeks?)\b"
        r"|\bage(?:d)?\s*\d{1,2}\s*(?:to|–|-)\s*\d{1,2}\b"
    ),

    "age_comparative": (
        # e.g. age ≥ 18, > 65 yrs, age < 2 years
        r"age\s*(?:≥|>|<=|<|≤|greater than|less than|more than|under|over|up to)\s*\d{1,2}\s*(?:years?|yrs?|months?|mos?|weeks?)\b"
        r"|(?:≥|>|<=|<|≤)\s*\d{1,2}\s*(?:years?|yrs?|months?|mos?|weeks?)(\s*of\s*age)?\b"
        r"|<\s*\d{1,2}\s*(months?|mos?|mo|yrs?|years?)(\s*of\s*age)?\b"
    ),

    # e.g. X to <Y years of age
    "age_range_comparative": (
        r"\b\d{1,2}\s*(to|–|-)\s*<\s*\d{1,2}\s*(years?|yrs?)(\s*of\s*age)?\b"
    ),

    # e.g. X–Y-year age
    "x-y-year-age": (
        r"\b\d{1,2}[-–]\d{1,2}[-\s]*year\s*age\b"
    ),

    "age_exact": (
        # e.g.  age 5 years, age 8 months
        r"\bage\s*\d{1,2}\s*(?:years?|yrs?|months?|mos?|weeks?)\b"
    ),

    "age_descriptor": (
        # e.g. 5 years old, 2-month-old
        r"\b\d{1,2}\s*(?:years?|yrs?|months?|mos?|weeks?)\s*old\b"
        r"|\b\d{1,2}[-–]?(?:month|week|year)[-–]old\b"
    ),

    "age_plus": (
        # e.g. 65 years and older
        r"\bage(?:d)?\s*\d{1,2}\s*(?:years?|yrs?)?\s*(?:and\s+(?:older|above|over|plus))\b"
    ),

    # Neonates: Birth to 27 days
    "neonates": (
        r"\bnewborns?\b"
        r"|\bneonates?\b"
        r"|\bneonatal\b"
        r"|\bbirth[-\s]*cohort\b"
    ),

    # Infants: 28 days to 23 months
    "infants": (
        r"\binfants?\b"
    ),

    # Children: 2 to 11 years
    "children": (
    r"\bchildren\b"
    r"|\bolder\s*children\b"
    ),

    # Adolescents: 12 to 17 years
    "adolescents": (
    r"adolescents?"
    ),

    # Pediatric (0–17): includes all above
    "pediatric": (
        r"\bpediatrics?\b"
        r"|\bpaediatrics?\b"
        r"|\bpaediatric\b"
        r"|\bpediatric\s*(populations?|patients?)\b"
    ),

    # Adults: 18 to 64 years
    "adults": (
        r"\badults?\b"
    ),

    # Elderly: 65+
    "elderly_patients": (
        r"\belderly\b"
        r"|\bseniors?\b"
        r"|\bolder\s*adults?\b"
        r"|\bgeriatric\s*(populations?|patients?)\b"
        r"|\baged\s*65\s*(and\s*older|plus|years?)?\b"
    ),

}

compiled_age_patterns = {
    label: re.compile(pattern, flags=re.IGNORECASE)
    for label, pattern in AGE_PATTERNS.items()
}


ROUTE_PATTERNS = {

    "intravenous": (
        r"(intra[\s\-_]*venous|i\.v\.|iv)[\s\-_]*(infusion|bolus)\b"
        r"|\bintra[\s\-_]*venous\b"
        r"|\bbolus\b"
        r"|i\.v\."
        r"|\biv\b"
    ),

    "intramuscular": (
        r"\bintra[\s\-_]*muscular\b"
        r"|\bim\b"
        r"|i\.m\."
        r"|\bim\b"
    ),

    "subcutaneous": (
        r"\bsub[\s\-_]*cutaneous\b"
        r"|\bsub[\s\-_]*cut\b"
        r"|\bsubq\b"
        r"|\bsc\s*route\b"
        r"|\bsq\s*route\b"
        r"|\bsc\b"
        r"|s\.c\."
    ),

    "oral": (
        r"\borally\b"
        r"|\boral\b"
        r"|\bpo\b"
        r"|p\.o\."
        r"|\bper\s*os\b"
    ),

    "sublingual": (
        r"\bsub[\s\-_]*lingually\b"
        r"|\bsub[\s\-_]*lingual\b"
        r"|\bsl\b"
        r"|s\.l\."
    ),

    "buccal": (
        r"\bbuccal\b"
        r"|\bbuc\b"
        r"|b\.u\.c\."
    ),

    "inhaled": (
        r"\binhalation\b"
        r"|\binhaled\b"
        r"|\bpulmonary\b"
        r"|\bvia[\s\-_]*inhalation\b"
    ),

    "intranasal": (
        r"\bintra[\s\-_]*nasal\b"
        r"|\bintra[\s\-_]*nasally\b"
        r"|\bnasal[\s\-_]*spray\b"
        r"|\bnasally\b"
        r"|i\.n\."
    ),

    "topical": (
        r"\btopical\b"
        r"|\bcutaneous\b"
        r"|\bapplied[\s\-_]*(to|on)[\s\-_]*skin\b"
    ),

    "transdermal": (
        r"\btransdermal\b"
        r"|\bpatch\b"
        r"|\btd\b"
        r"|t\.d\."
    ),

    "intradermal": (
        r"\bintrar[\s\-_]*dermal\b"
        r"|\bintradermal\b"
        r"|\bintrar[\s\-_]*dermally\b"
        r"|i\.d\."
    ),

    "rectal": (
        r"\brectal(ly)?\b"
        r"|\bsuppositor(y|ies)\b"
        r"|\bpr\b"
        r"|p\.r\."
        r"|\bper[\s\-_]*rectum\b"
    ),

    "vaginal": (
        r"\bvaginal(ly)?\b"
        r"|\bpv\b"
        r"|p\.v\."
        r"|\bper[\s\-_]*vaginam\b"
    ),

    "intrauterine": (
        r"\bintra[\s\-_]*uterine\b"
        r"|\biu\s*route\b"
        r"|i\.u\."
    ),

    "intrathecal": (
        r"\bintra[\s\-_]*thecal\b"
        r"|\bit\b"
        r"|i\.t\."
    ),

    "epidural": (
        r"\bepidural\b"
        r"|\bepi\b"
        r"|e\.p\.i\."
    ),
    "intraperitoneal": (
        r"\bintraperitoneal\b"
        r"|\bip\s*route\b"
        r"|i\.p\."
        r"|\bip\b"
    ),
    "intragastric": (
        r"i\.g\."
        r"|\bintragastric\b"
    )
}


compiled_route_patterns = {
    route: re.compile(pattern, flags=re.IGNORECASE)
    for route, pattern in ROUTE_PATTERNS.items()
}

DOSE_PATTERN = {

    "dose_pattern": (
        r"\b(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(\.\d+)?)\s*"
        r"(?:"
            r"(mg|g|µg|mcg|ug|ng|mpk)"
            r"(?:[\s\.·/]*"
                r"(kg|kg[-\s]*1|kg⁻¹|m2|m²|m\^2)"
                r"(?:\^[-−]?[1-3])?"  
                r"(?:[\s\.·/]*"
                    r"(kg|m2|m²)"
                    r"(?:\^[-−]?[1-3])?" 
                r")?"
            r")?"
        r"|"
            r"\(\s*"
            r"(mg|g|µg|mcg|ug|ng|mpk)"
            r"(?:[\s\.·/]*"
                r"(kg|kg[-\s]*1|kg⁻¹|m2|m²|m\^2)"
                r"(?:\^[-−]?[1-3])?"  
                r"(?:[\s\.·/]*"
                    r"(kg|m2|m²)"
                    r"(?:\^[-−]?[1-3])?"
                r")?"
            r")?"
            r"\s*\)"
        r")\b"
    ),

    "dose_range_pattern": (
        r"\b\d+(\.\d+)?\s*[-–]\s*\d+(\.\d+)?\s*"
        r"(?:\(\s*)?" 
        r"(mg|g|µg|mcg|ug|ng|mpk)"
        r"(?:[\s\.·/]*"
            r"(kg|kg[-\s]*1|kg⁻¹|kg\^-1|m2|m²|m\^2)"
            r"(?:\^[-−]?[1-3])?"  
            r"(?:[\s\.·/]*"
                r"(kg|m2|m²|m[-\s]*2)"
                r"(?:\^[-−]?[1-3])?"
            r")?"
        r")?"
        r"(?:\s*\))?"  
        r"\b"
    ),

    "dose_bracket_pattern" : (
    r"\b\d+(\.\d+)?\s*"
    r"\(\s*"
    r"(mg|g|µg|mcg|ug|ng|mpk)"
    r"(?:\s*/\s*"
    r"(kg|kg[-\s]*1|kg⁻¹|kg\^-1|bw))?"  
    r"\s*\)"),

    "dose_double_pattern": (
        r"\b\d{1,3}(?:,\d{3})*(?:\.\d+)?"
        r"\s*/\s*"
        r"\d{1,3}(?:,\d{3})*(?:\.\d+)?"
        r"\s*(mg|g|µg|mcg|ug|ng|mpk)\b"
    ),

    }


compiled_dose_patterns = {
    label: re.compile(pattern, flags=re.IGNORECASE)
    for label, pattern in DOSE_PATTERN.items()
}

WEIGHT_PATTERNS = {
    "weight_value": r"\b\d+(\.\d+)?[-\s]*(kilograms?|kg)\b",
    "weight_range": r"\b\d+(\.\d+)?[-\s]*[-–][-\s]*\d+(\.\d+)?[-\s]*(kilograms?|kg)\b",
    "weight_range_to_lt": r"\b\d+(\.\d+)?\s*(kg|kilograms?)\s*(to|[-–])\s*(<|≤)?\s*\d+(\.\d+)?\s*(kg|kilograms?)\b",
    "weight_threshold": r"(≥|<=|≤|>=|<|>)\s*\d+(\.\d+)?\s*(kilograms?|kg)\b",
    "weight_mean_sd": r"\b\d+(\.\d+)?\s*(±|\+/-|\(\+/-\))\s*\d+(\.\d+)?\s*(kilograms?|kg)\b",
    "normal": r"normal[-\s]*weight",
    "non-obese": r"\bnon[-\s]*obese\b",
    "overweight": r"\boverweight\b",
    "underweight": r"\bunderweight\b",
    "morbidly_obese": r"\b(morbidly|severely)[-\s]*obese\b",
    "obese": r"\bobese\b",
}

compiled_weight_patterns = {
    label: re.compile(pattern, flags=re.IGNORECASE)
    for label, pattern in WEIGHT_PATTERNS.items()
}




