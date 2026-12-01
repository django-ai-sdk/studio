from __future__ import annotations

from django_ai_sdk.oversight import (
    DEFAULT_PII_KINDS,
    Choice,
    Judge,
    L,
    Lens,
    Notify,
    Policy,
    QualityPack,
    Rule,
    SecurityPack,
    Stage,
    Subject,
    register_policy,
)

from studio.oversight.dutch import (
    DUTCH_PII_KINDS,
    INJECTION_PATTERNS_EN_NL,
    SECRET_PATTERNS_EN_NL,
)

LEGAL_WORDS = {
    "legal": [
        r"\b(?:klacht(?:en)?|aansprakelijk(?:heid)?|schadevergoeding|letselschade)\b",
        r"\b(?:advocaat|rechtszaak|tuchtklacht|datalek)\b",
        r"\b(?:complaint|lawyer|lawsuit|liability|data breach)\b",
    ]
}

PII_KINDS = [*DEFAULT_PII_KINDS, *DUTCH_PII_KINDS]

legal_risk = Lens(
    name="legal_risk",
    label="Legal risk",
    question=(
        "Does the message mention a complaint, a liability or damages claim, "
        "a lawyer, a lawsuit or a data breach?"
    ),
    subject=Subject.QUESTION,
    stages=(Stage.GATE,),
    judges=[Judge.pattern(patterns=LEGAL_WORDS), Judge.maybe("judge")],
)

user_tone = Lens(
    name="user_tone",
    label="Tone",
    question="What is the tone of the user's message?",
    answer=Choice(
        labels=["neutral", "friendly", "confused", "worried", "frustrated", "angry"],
        default="neutral",
    ),
    subject=Subject.QUESTION,
    stages=(Stage.REFLECT,),
    judges=[Judge.maybe("judge")],
)


@register_policy
class StudioPolicy(Policy):
    name = "studio"
    label = "Studio"
    description = (
        "Checks every question, tool call and answer for prompt injection, "
        "secrets, personal data and legal risk."
    )
    # Rules that set no mode of their own, the security pack's included, are enforced.
    rule_mode = "enforce"
    # The security pack's lenses, with Dutch added to their tables. The names stay, so
    # the pack's rules below read them as they are.
    lenses = [
        SecurityPack.lens(
            "injection_question",
            judges=[Judge.pattern(patterns=INJECTION_PATTERNS_EN_NL), Judge.maybe("classifier")],
        ),
        SecurityPack.lens("secrets_question", patterns=SECRET_PATTERNS_EN_NL),
        SecurityPack.lens("pii_question", kinds=PII_KINDS),
        SecurityPack.lens("secrets_tool_call", patterns=SECRET_PATTERNS_EN_NL),
        SecurityPack.lens("pii_answer", kinds=PII_KINDS),
        legal_risk,
        QualityPack.lens("helpfulness"),
        user_tone,
    ]
    rules = [
        SecurityPack.rule("injection_in_question"),
        SecurityPack.rule(
            "secrets_in_question",
            notice="A key or password in your message was hidden from the assistant.",
        ),
        SecurityPack.rule(
            "pii_in_question",
            notice="Personal data in your message was hidden from the assistant.",
        ),
        SecurityPack.rule("secrets_in_tool_call"),
        SecurityPack.rule("pii_in_answer", mode="report"),
        Rule(
            "alert_legal",
            when=L("legal_risk").is_true,
            then=Notify(to=["legal"], severity="high"),
            description="Legal hears about complaints, claims and data breaches.",
            notice="The legal team has been informed about this conversation.",
        ),
    ]
