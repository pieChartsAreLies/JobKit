from src.pipeline.filter import matches_title_filter
from src.profile.models import Rubric, Archetype

def make_rubric(**overrides) -> Rubric:
    defaults = dict(
        archetypes=[Archetype(name="X", description="", score_range=(5,8), fit_assessment="")],
        penalties=[], boosts=[], keywords=["data", "analytics"],
        title_include_pattern=r"(VP|Director|Head).*(Data|Analytics|BI)",
        title_exclude_terms=["data scientist", "data analyst", "data engineer", "machine learning"],
    )
    defaults.update(overrides)
    return Rubric(**defaults)

def test_director_data_matches():
    assert matches_title_filter("Director of Data Analytics", make_rubric()) is True

def test_vp_analytics_matches():
    assert matches_title_filter("VP, Analytics and BI", make_rubric()) is True

def test_data_scientist_excluded():
    assert matches_title_filter("Senior Data Scientist", make_rubric()) is False

def test_data_engineer_excluded():
    assert matches_title_filter("Staff Data Engineer", make_rubric()) is False

def test_marketing_director_no_match():
    assert matches_title_filter("Director of Marketing", make_rubric()) is False

def test_head_of_data_matches():
    assert matches_title_filter("Head of Data", make_rubric()) is True

def test_no_rubric_pattern_allows_all():
    rubric = make_rubric(title_include_pattern=None, title_exclude_terms=[])
    assert matches_title_filter("Anything Goes", rubric) is True
