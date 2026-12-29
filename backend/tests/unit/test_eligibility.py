import pytest

from app.services.eligibility import split_eligibility


def split(text: str) -> list[tuple[str, str, list[str]]]:
    groups = split_eligibility(text)
    return [(group.kind, group.heading, [rule.text for rule in group.rules]) for group in groups]


def test_the_usual_two_lists() -> None:
    text = r"""Inclusion Criteria:

* Type 2 diabetes
* One of these:

  * HbA1c \>7%
  * BMI \<35

Exclusion Criteria:

1. Pregnancy
2. Heart failure"""
    assert split(text) == [
        (
            "inclusion",
            "Inclusion Criteria",
            ["Type 2 diabetes", "One of these:", "HbA1c >7%", "BMI <35"],
        ),
        ("exclusion", "Exclusion Criteria", ["1. Pregnancy", "2. Heart failure"]),
    ]
    assert [rule.level for rule in split_eligibility(text)[0].rules] == [0, 0, 1, 1]


def test_rules_for_several_groups_of_people() -> None:
    text = """Inclusion Criteria for healthy individuals:
* Over 18
For this study, eligible offspring will be those that:
* Over 5
Offspring exclusion criteria include:
* Asthma"""
    assert [kind for kind, _, _ in split(text)] == ["inclusion", "inclusion", "exclusion"]


@pytest.mark.parametrize(
    "line",
    [
        "Patients with treated brain metastases may be eligible if:",
        "Patients are eligible again after 6 months:",
        "Other inclusion/exclusion criteria may apply",
        "Must meet all inclusion criteria at the second visit.",
    ],
)
def test_an_exception_does_not_end_the_exclusion_list(line: str) -> None:
    text = f"Exclusion Criteria:\n* Brain metastases\n{line}\n* Stable for 4 weeks"
    assert split(text) == [
        ("exclusion", "Exclusion Criteria", ["Brain metastases", line, "Stable for 4 weeks"])
    ]


def test_a_sentence_under_a_heading_introduces_the_list() -> None:
    text = "Exclusion Criteria:\nPatients who meet any of these are excluded:\n* Pregnancy"
    assert split(text) == [
        (
            "exclusion",
            "Exclusion Criteria",
            ["Patients who meet any of these are excluded:", "Pregnancy"],
        )
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Adults with asthma", [("other", "Details", ["Adults with asthma"])]),
        ("Exclusion criteria: Pregnancy", [("exclusion", "Exclusion criteria", ["Pregnancy"])]),
        (
            "* Exclusion Criteria:\n* Pregnancy",
            [("exclusion", "Exclusion Criteria", ["Pregnancy"])],
        ),
        (
            "Inclusion Criteria:\nInclusion Criteria:\n- A",
            [("inclusion", "Inclusion Criteria", ["A"])],
        ),
        ("", []),
    ],
)
def test_unusual_texts(text: str, expected: list[tuple[str, str, list[str]]]) -> None:
    assert split(text) == expected
