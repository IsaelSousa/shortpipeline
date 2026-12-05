from shortpipeline import config
from shortpipeline.pipeline.writing import CLARITY_HINT, needs_clarity_rewrite


def test_low_clarity_forces_rewrite_even_with_high_score():
    assert needs_clarity_rewrite({"hook": 9, "clareza": 5}, 8)
    assert not needs_clarity_rewrite({"clareza": 8}, 8)
    assert not needs_clarity_rewrite({"hook": 9}, 8)
    assert not needs_clarity_rewrite({"clareza": "n/a"}, 8)


def test_prompts_demand_explicit_plot():
    assert "clareza" in config.CRITIC_PROMPT
    for must in ("personagem", "regra", "quebrada", "revelação final"):
        assert must in CLARITY_HINT
