"""Unit coverage for bulk-import title matching transforms and acceptance rules."""

import asyncio
from types import SimpleNamespace

from app.api.v1.sources import _parse_year_from_name
from app.services import import_service
from app.services.import_service import (
    _clean_folder_title,
    _find_confident_match,
    _normalize_title,
    _scene_clean_title,
    _search_variants,
)


def _candidate(tmdb_id, title, year=None, provider="tmdb", original_title=None):
    date = f"{year}-01-01" if year else None
    return SimpleNamespace(
        provider=provider,
        tmdb_id=tmdb_id,
        title=title,
        original_title=original_title,
        release_date=date,
        first_air_date=date,
    )


def _item(title, year=None):
    return SimpleNamespace(
        title=title,
        year=year,
        folder_path=title,
        matched=False,
        tmdb_id=None,
        media_type=None,
    )


def _run_match(item, routes, monkeypatch):
    """routes: {(query, media_type, year): [candidates]}; missing key -> []."""

    async def fake_search_media(**kwargs):
        key = (kwargs["q"], kwargs["media_type"], kwargs["year"])
        return SimpleNamespace(candidates=list(routes.get(key, [])))

    monkeypatch.setattr(import_service.metadata_api, "search_media", fake_search_media)
    return asyncio.run(_find_confident_match(item, {}, ["tmdb"], db=None))


# --- _clean_folder_title ---------------------------------------------------

def test_clean_folder_title_keeps_bare_year_title():
    assert _clean_folder_title("1923") == "1923"
    assert _clean_folder_title("1917") == "1917"
    assert _clean_folder_title("1883") == "1883"


def test_clean_folder_title_strips_separate_year():
    assert _clean_folder_title("1917 (2019)") == "1917"
    assert _clean_folder_title("Blade Runner 2049 (2017)") == "Blade Runner 2049"
    assert _clean_folder_title("Avengers, The (2012)") == "Avengers, The"
    assert _clean_folder_title("Beta 2021") == "Beta"


# --- _normalize_title ------------------------------------------------------

def test_normalize_title_is_article_insensitive():
    assert _normalize_title("The Avengers") == _normalize_title("Avengers, The")
    assert _normalize_title("A Charlie Brown Thanksgiving") == _normalize_title(
        "Charlie Brown Thanksgiving"
    )
    assert _normalize_title("Singin' in the Rain") == _normalize_title(
        "Singin&apos; in the Rain"
    )


# --- _scene_clean_title ----------------------------------------------------

def test_scene_clean_title_strips_release_name():
    assert (
        _scene_clean_title("A.Charlie.Brown.Thanksgiving.1973.1080p.BluRay.x264-HANDJOB")
        == "A Charlie Brown Thanksgiving"
    )
    assert _scene_clean_title("Cube.2.Hypercube.2002.720p.HDTV.x264") == "Cube 2 Hypercube"
    assert _scene_clean_title("Groundhog.Day.1993.2160p.UHD.BluRay.X265") == "Groundhog Day"


def test_search_variants_include_article_and_scene_forms():
    variants = _search_variants("Avengers, The (2012)")
    assert variants[0] == "Avengers, The"
    assert "The Avengers" in variants
    dotted = _search_variants("Cube.1997.720p.BluRay.x264-GROUP")
    assert dotted[0] == "Cube.1997.720p.BluRay.x264-GROUP"
    assert "Cube" in dotted


# --- _parse_year_from_name -------------------------------------------------

def test_parse_year_bare_year_is_title_not_year():
    assert _parse_year_from_name("1883") is None
    assert _parse_year_from_name("1923") is None


def test_parse_year_prefers_suffix_year():
    assert _parse_year_from_name("Blade Runner 2049 (2017)") == 2017
    assert _parse_year_from_name("1917 (2019)") == 2019
    assert _parse_year_from_name("300 (2006)") == 2006
    assert _parse_year_from_name("Beta 2021") == 2021


def test_parse_year_scene_names():
    assert _parse_year_from_name("Cube.1997.720p.BluRay.x264-GROUP") == 1997
    assert _parse_year_from_name("Almost.Christmas.2016.1080p.BluRay.x264-GECKOS") == 2016


# --- _find_confident_match -------------------------------------------------

def test_match_pure_year_show_title(monkeypatch):
    # Folder "1923" with no year: title must survive cleaning and match TV.
    routes = {
        ("1923", "tv", None): [_candidate(157744, "1923", 2022)],
    }
    result = _run_match(_item("1923"), routes, monkeypatch)
    assert result == ("tmdb", 157744, "tv")


def test_match_article_suffix_folder(monkeypatch):
    routes = {
        ("Avengers, The", "movie", 2012): [_candidate(24428, "The Avengers", 2012)],
    }
    result = _run_match(_item("Avengers, The (2012)", 2012), routes, monkeypatch)
    assert result == ("tmdb", 24428, "movie")


def test_match_via_original_title(monkeypatch):
    routes = {
        ("Cidade de Deus", "movie", 2002): [
            _candidate(95, "City of God", 2002, original_title="Cidade de Deus")
        ],
    }
    result = _run_match(_item("Cidade de Deus (2002)", 2002), routes, monkeypatch)
    assert result == ("tmdb", 95, "movie")


def test_match_year_off_by_one_via_tolerant_pass(monkeypatch):
    # Strict (year-filtered) search finds nothing; unfiltered finds the
    # exact title one year later.
    routes = {
        ("300", "movie", None): [_candidate(934, "300", 2007)],
    }
    result = _run_match(_item("300 (2006)", 2006), routes, monkeypatch)
    assert result == ("tmdb", 934, "movie")


def test_no_match_when_exact_title_year_far_off(monkeypatch):
    routes = {
        ("300", "movie", None): [_candidate(934, "300", 2020)],
    }
    result = _run_match(_item("300 (2006)", 2006), routes, monkeypatch)
    assert result is None


def test_no_match_when_tolerant_pass_ambiguous(monkeypatch):
    routes = {
        ("Home", "movie", None): [
            _candidate(1, "Home", 2015),
            _candidate(2, "Home", 2016),
        ],
    }
    result = _run_match(_item("Home (2015)", 2015), routes, monkeypatch)
    assert result is None


def test_match_scene_name_via_scene_variant(monkeypatch):
    routes = {
        ("Groundhog Day", "movie", 1993): [_candidate(137, "Groundhog Day", 1993)],
    }
    result = _run_match(
        _item("Groundhog.Day.1993.2160p.UHD.BluRay.X265-IAMABLE", 1993),
        routes,
        monkeypatch,
    )
    assert result == ("tmdb", 137, "movie")
