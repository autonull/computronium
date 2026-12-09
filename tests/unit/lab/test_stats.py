"""The lab's statistics: a claim needs five seeds, a margin and a p-value."""

from __future__ import annotations

from computronium.lab.stats import MIN_SEEDS, Contrast, paired_contrast


def test_too_few_seeds_is_a_coordinate() -> None:
    contrast = paired_contrast(
        "credit=target_inversion",
        [0.62, 0.61, 0.63],
        [0.50, 0.50, 0.50],
        margin=0.01,
    )
    assert contrast.n == 3
    assert contrast.verdict == "coordinate"
    assert contrast.effect is not None and contrast.effect > 0.1


def test_a_clear_paired_effect_is_a_claim() -> None:
    treatment = [0.64, 0.61, 0.59, 0.66, 0.62, 0.60, 0.63, 0.65]
    control = [0.50, 0.49, 0.48, 0.51, 0.50, 0.49, 0.50, 0.51]
    contrast = paired_contrast("credit=target_inversion", treatment, control)
    assert contrast.n == MIN_SEEDS + 3
    assert contrast.verdict == "claim", contrast.to_dict()
    assert contrast.p_value is not None and contrast.p_value < 0.05


def test_a_noisy_null_is_a_negative() -> None:
    diffs = [0.002, -0.001, 0.000, 0.001, -0.002, 0.001, 0.000, -0.001]
    treatment = [0.50 + diff for diff in diffs]
    control = [0.50] * len(diffs)
    contrast = paired_contrast("geometry=recurrent", treatment, control, margin=0.05)
    assert contrast.verdict == "negative", contrast.to_dict()


def test_identical_paired_differences_are_not_a_verdict() -> None:
    """Five identical diffs are one measurement repeated, not evidence."""
    control = [0.50, 0.49, 0.48, 0.51, 0.50]
    better = paired_contrast("update=adam", [value + 0.1 for value in control], control)
    worse = paired_contrast("update=adam", [value - 0.1 for value in control], control)
    assert better.verdict == "coordinate", better.to_dict()
    assert worse.verdict == "coordinate", worse.to_dict()


def test_mismatched_arms_are_refused() -> None:
    import pytest

    with pytest.raises(ValueError):
        paired_contrast("x", [0.1, 0.2], [0.1])


def test_the_contrast_is_serializable() -> None:
    contrast = Contrast("x", 0, None, None, None, None, None, "coordinate")
    assert contrast.to_dict()["verdict"] == "coordinate"
