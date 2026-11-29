import asyncio
from typing import Any, Dict, List, Mapping, Optional

from app.services.providers.registry import PROVIDER_ORDER

ProviderMap = Mapping[str, Any]


def normalize_candidate(
    record: Dict[str, Any], provider: str, media_type: str
) -> Dict[str, Any]:
    """Normalize one provider record to the existing candidate shape."""
    return {
        "tmdb_id": record.get("id", 0),
        "title": record.get("title") or record.get("name") or "",
        "original_title": record.get("original_title") or record.get("original_name"),
        "release_date": record.get("release_date"),
        "first_air_date": record.get("first_air_date"),
        "overview": record.get("overview"),
        "poster_path": record.get("poster_path"),
        "backdrop_path": record.get("backdrop_path"),
        "vote_average": record.get("vote_average", 0),
        "vote_count": record.get("vote_count", 0),
        "media_type": record.get("media_type") or media_type,
        "genre_ids": record.get("genre_ids", []),
        "provider": provider,
    }


async def search_all_providers(
    query: str,
    media_type: str,
    year: Optional[int],
    enabled_providers: List[str],
    providers: ProviderMap,
) -> List[Dict[str, Any]]:
    """Search every enabled provider, merge results, and isolate failures."""
    ordered_providers = [
        provider for provider in PROVIDER_ORDER if provider in enabled_providers
    ]
    available = [
        (provider, providers[provider])
        for provider in ordered_providers
        if providers.get(provider) is not None
    ]
    if not available:
        return []

    outcomes = await asyncio.gather(
        *(
            provider_service.search(query, media_type, year)
            for _, provider_service in available
        ),
        return_exceptions=True,
    )

    candidates: List[Dict[str, Any]] = []
    seen = set()
    for (provider, _), outcome in zip(available, outcomes):
        if isinstance(outcome, BaseException) or not isinstance(outcome, list):
            continue
        for record in outcome:
            if not isinstance(record, dict):
                continue
            candidate = normalize_candidate(record, provider, media_type)
            key = (candidate["provider"], candidate["tmdb_id"])
            if key in seen:
                continue
            seen.add(key)
            candidates.append(candidate)

    return candidates
