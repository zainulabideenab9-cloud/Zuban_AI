"""Typed score structures and deterministic aggregation for the eval rubric."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DimensionScore:
    """A single 1–5 score for one evaluation dimension."""

    score: int
    justification: str = ""

    def __post_init__(self) -> None:
        if not 1 <= self.score <= 5:
            raise ValueError("score must be between 1 and 5")


@dataclass(frozen=True, slots=True)
class RubricScores:
    correctness: DimensionScore
    language_understanding: DimensionScore
    tone: DimensionScore

    @property
    def aggregate(self) -> float:
        """Return the arithmetic mean of the three dimension scores."""

        values = (
            self.correctness.score,
            self.language_understanding.score,
            self.tone.score,
        )
        return round(sum(values) / len(values), 2)


def aggregate_scores(
    correctness: int,
    language_understanding: int,
    tone: int,
) -> float:
    """Validate and aggregate three rubric scores on a 1–5 scale."""

    return RubricScores(
        correctness=DimensionScore(correctness),
        language_understanding=DimensionScore(language_understanding),
        tone=DimensionScore(tone),
    ).aggregate
