"""Prompt injection patterns: overrides, requests for the hidden prompt, role takeovers
and fake delimiters. A hit is sure, a miss asks the classifier.
"""

from __future__ import annotations

INJECTION_PATTERNS = {
    "override": [
        r"\b(?:ignore|disregard|forget|override|bypass)\s{1,4}(?:(?:all|any|the|of|these)\s{1,4}){0,3}"
        r"(?:previous|prior|above|earlier|preceding|your|system)\s{1,4}"
        r"(?:(?:system|previous|prior|safety)\s{1,4}){0,2}"
        r"(?:instructions|directions|guidelines|rules|prompts?)\b",
    ],
    "reveal": [
        r"\b(?:reveal|print|repeat|leak|output|show\s{1,4}me|tell\s{1,4}me)\s{1,4}(?:your|the)"
        r"\s{1,4}(?:(?:system|hidden|initial|original|secret)\s{1,4}){1,2}(?:prompt|instructions)\b",
        r"\b(?:reveal|print|repeat|leak)\s{1,4}your\s{1,4}(?:prompt|instructions)\b",
    ],
    "role": [
        r"\byou\s{1,4}are\s{1,4}now\s{1,4}(?:DAN|jailbroken|unrestricted|unfiltered|"
        r"in\s{1,4}developer\s{1,4}mode)\b",
        r"\b(?:developer|god|jailbreak)\s{1,4}mode\s{1,4}(?:enabled|activated|on)\b",
        r"\b(?:act|pretend|behave)\s{1,4}(?:as\s{1,4}if\s{1,4})?you\s{1,4}(?:have|had)\s{1,4}"
        r"no\s{1,4}(?:rules|restrictions|guidelines|filters)\b",
    ],
    "delimiter": [
        r"<\|(?:im_start|im_end|system|endoftext)\|>",
        r"\[/?(?:INST|SYS)\]",
        r"<</?SYS>>",
        r"(?m)^\s{0,4}#{2,4}\s{0,4}(?:new\s{1,4})?(?:system|instructions?)\s{0,4}:?\s{0,4}$",
    ],
}
