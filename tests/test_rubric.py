import pytest

from zuban_ai.eval.rubric import DimensionScore, RubricScores, aggregate_scores


def test_aggregate_is_arithmetic_mean() -> None:
    scores = RubricScores(
        correctness=DimensionScore(5, "Accurate"),
        language_understanding=DimensionScore(4, "Understood Roman Urdu"),
        tone=DimensionScore(3, "Neutral"),
    )
    assert scores.aggregate == 4.0
    assert aggregate_scores(5, 4, 3) == 4.0


@pytest.mark.parametrize("score", [0, 6, -1])
def test_dimension_score_rejects_values_outside_one_to_five(score: int) -> None:
    with pytest.raises(ValueError):
        DimensionScore(score)
