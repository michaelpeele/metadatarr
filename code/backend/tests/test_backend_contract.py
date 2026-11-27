import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


class BackendContractTest(unittest.TestCase):
    def read(self, relative_path):
        return (ROOT / relative_path).read_text(encoding="utf-8")

    def test_api_prefix(self):
        config = self.read("code/backend/app/core/config.py")
        main = self.read("code/backend/app/main.py")
        self.assertIn('API_V1_STR: str = "/v1"', config)
        self.assertIn('app.include_router(api_router, prefix=settings.API_V1_STR)', main)

    def test_auth_status_route(self):
        auth = self.read("code/backend/app/api/v1/auth.py")
        self.assertIn('@router.get("/keys/status", response_model=KeyStatusResponse)', auth)
        self.assertIn('current_key: str = Depends(get_current_api_key)', auth)
        self.assertIn('active=True', auth)

    def test_settings_contract(self):
        settings = self.read("code/backend/app/api/v1/settings.py")
        self.assertIn('@router.get("", response_model=SettingsResponse)', settings)
        self.assertIn('@router.patch("", response_model=SettingsResponse)', settings)
        self.assertIn('def mask_api_key(key: Optional[str]) -> Optional[str]:', settings)
        self.assertIn('cache_ttl_days: int = 30', settings)
        self.assertIn('@router.post("/cache/cleanup", status_code=status.HTTP_200_OK)', settings)

    def test_source_contract(self):
        sources = self.read("code/backend/app/api/v1/sources.py")
        for decorator in [
            '@router.post("", response_model=SourceResponse',
            '@router.get("", response_model=List[SourceResponse])',
            '@router.get("/{source_id}", response_model=SourceDetailResponse)',
            '@router.patch("/{source_id}", response_model=SourceResponse)',
            '@router.get("/{source_id}/items", response_model=SourceItemsResponse)',
            '@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)',
        ]:
            self.assertIn(decorator, sources)

    def test_match_contract(self):
        matches = self.read("code/backend/app/api/v1/matches.py")
        for decorator in [
            '@router.get("/search", response_model=SearchMatchesResponse)',
            '@router.get("", response_model=List[MatchResponse])',
            '@router.post("", response_model=MatchResponse',
            '@router.delete("/{match_id}", status_code=status.HTTP_204_NO_CONTENT)',
            '@router.post("/unmatch", status_code=status.HTTP_204_NO_CONTENT)',
        ]:
            self.assertIn(decorator, matches)

    def test_metadata_alpha_contract(self):
        metadata = self.read("code/backend/app/api/v1/metadata.py")
        for decorator in [
            '@router.get("/search", response_model=MediaSearchResult)',
            '@router.get("/{tmdb_id}", response_model=MetadataResponse)',
            '@router.get("/{tmdb_id}/images")',
        ]:
            self.assertIn(decorator, metadata)

    def test_single_health_route(self):
        main = self.read("code/backend/app/main.py")
        api_init = self.read("code/backend/app/api/v1/__init__.py")
        self.assertIn('@app.get("/health")', main)
        self.assertNotIn('health', api_init)
        self.assertFalse((ROOT / "code/backend/app/api/health.py").exists())


if __name__ == "__main__":
    unittest.main()
