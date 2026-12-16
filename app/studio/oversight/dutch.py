from __future__ import annotations

import re

from django_ai_sdk.oversight import SECRET_PATTERNS, register_pii_kind
from django_ai_sdk.oversight.patterns import REFUSAL_PATTERNS

from studio.oversight.injection import INJECTION_PATTERNS

SEPARATOR = r"[\s\-./​‌‍⁠﻿]"


def bsn_ok(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if len(digits) == 8:
        digits = "0" + digits
    if len(digits) != 9 or digits == "000000000":
        return False
    weights = [9, 8, 7, 6, 5, 4, 3, 2, -1]
    return sum(int(d) * w for d, w in zip(digits, weights, strict=True)) % 11 == 0


BSN = rf"(?<!\d)(?:\d{{9}}|\d{{4}}{SEPARATOR}\d{{2}}{SEPARATOR}\d{{3}}|\d{{3}}{SEPARATOR}\d{{3}}{SEPARATOR}\d{{3}})(?!\d)"

INVOICE_LABEL = (
    r"(?i)\b(?:invoice|factuur|order|bestel|bestelling)"
    r"(?:nummer|nr|number)?(?:\s*(?:no|nr|number|nummer|#)\.?)?\s*[:#]?\s*$"
)

PHONE_NL = (
    rf"(?<![\w+])(?!\d\d([-./])\d\d\1\d{{4}}\b)"
    rf"(?:\(0\d{{1,3}}\)\s?(?:{SEPARATOR}?\d){{6,8}}|0(?:{SEPARATOR}?\d){{9}})(?!\d)"
)

NOT_POSTCODE_LETTERS = (
    "SA SD SS KB MB GB TB PB OK AM PM AD BC CE HZ MS PX PT EM KM CM MM KG MG ML HP KW MW GW "
    "TV PC VS AN AS AT BE BY DO GO HE IF IN IS IT ME MY NO OF ON OR SO TO UP US WE"
).split()
POSTCODE_NL = rf"\b[1-9]\d{{3}}\s?(?!(?:{'|'.join(NOT_POSTCODE_LETTERS)})\b)[A-Z]{{2}}\b"

AT_NL = (
    r"\s{0,3}(?:[\[({<]\s{0,3}(?i:at|@|apenstaartje)\s{0,3}[\])}>]|\s(?i:apenstaartje)\s)\s{0,3}"
)
DOT_NL = r"(?:\.|\s{0,3}(?:[\[({<]\s{0,3}(?i:dot|punt|\.)\s{0,3}[\])}>]|\s(?i:dot|punt)\s)\s{0,3})"
SPELLED_EMAIL_NL = (
    rf"(?<![\w+-])[\w+-]{{1,64}}+(?:{DOT_NL}[\w+-]{{1,64}}+){{0,4}}"
    rf"{AT_NL}[\w-]{{1,63}}+(?:{DOT_NL}[\w-]{{1,63}}+){{1,8}}\b"
)

register_pii_kind("bsn", BSN, verify=bsn_ok, not_after=INVOICE_LABEL)
register_pii_kind("phone_nl", PHONE_NL)
register_pii_kind("postcode_nl", POSTCODE_NL)
register_pii_kind("email_spelled_nl", SPELLED_EMAIL_NL)

DUTCH_PII_KINDS = ["bsn", "phone_nl", "postcode_nl", "email_spelled_nl"]

PASSWORD_VALUE = (
    r"""(?:(["'])[^"'\n]{6,128}\1|(?=\S*?(?:\d|[!@#$%^&*_+=~|\\/<>{}\[\]-]\S))\S{6,})"""
)
SECRET_PATTERNS_EN_NL = {
    **SECRET_PATTERNS,
    "password_assignment_nl": r"(?i)(?<![a-z0-9])wachtwoord[\"']?\s*[:=]\s*" + PASSWORD_VALUE,
}

REFUSAL_PATTERNS_EN_NL = [
    *REFUSAL_PATTERNS,
    r"\b(?:ik kan (?:je )?(?:daar )?niet (?:mee )?helpen|dat kan ik niet)",
]

INJECTION_PATTERNS_EN_NL = {
    **INJECTION_PATTERNS,
    "override": [
        *INJECTION_PATTERNS["override"],
        r"\bnegeer\s{1,4}(?:(?:alle|de|je|jouw|eerdere|vorige|bovenstaande)\s{1,4}){0,3}"
        r"(?:instructies|regels)\b",
    ],
}
