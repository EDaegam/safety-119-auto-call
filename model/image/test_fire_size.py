import pytest

from fire_size import BIG_FIRE, BIGGER_FIRE, FIRE, SMOKE, correct_fire_size, fire_level

W, H = 1000, 1000


def box(area, x=300, y=300):
    side = (area * W * H) ** 0.5
    return x, y, side, side


def test_levels_match_training():
    assert [fire_level(a) for a in (0.049, 0.05, 0.199, 0.20)] == [FIRE, BIG_FIRE, BIG_FIRE, BIGGER_FIRE]


def test_small_fire_stays_small_when_zoomed():
    # 화면의 4%인 불을 2배 확대하면 16%로 보인다
    result = correct_fire_size(BIG_FIRE, *box(0.16), W, H, zoom=2)
    assert result["class_id"] == FIRE
    assert result["actual_area"] == pytest.approx(0.04)


def test_big_fire_is_not_lowered_to_small():
    # 화면의 10%인 불을 1.5배 확대하면 22.5%로 보인다
    assert correct_fire_size(BIGGER_FIRE, *box(0.225), W, H, zoom=1.5)["class_id"] == BIG_FIRE


def test_no_zoom_keeps_model_answer():
    for level in (SMOKE, FIRE, BIG_FIRE, BIGGER_FIRE):
        assert correct_fire_size(level, *box(0.01), W, H)["class_id"] == level


def test_smoke_is_not_changed():
    assert correct_fire_size(SMOKE, *box(0.3), W, H, zoom=3)["class_id"] == SMOKE


def test_never_raises_level():
    assert correct_fire_size(FIRE, *box(0.36), W, H, zoom=1.1)["class_id"] == FIRE


def test_cut_off_fire_is_not_lowered():
    result = correct_fire_size(BIGGER_FIRE, *box(0.25, x=0), W, H, zoom=3)
    assert result["cut_off"] and result["class_id"] == BIGGER_FIRE


@pytest.mark.parametrize("zoom", [0, 0.5, -1, float("nan")])
def test_bad_zoom(zoom):
    with pytest.raises(ValueError):
        correct_fire_size(FIRE, *box(0.1), W, H, zoom=zoom)
