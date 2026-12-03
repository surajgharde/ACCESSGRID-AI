"""Pune demo persistence and public map configuration regression coverage."""
import pytest
from pydantic import ValidationError
from app.core.config import Settings, get_settings
from app.seed import seed_demo_data


async def test_pune_seed_is_idempotent_and_demo_filter_works(client, database, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, 'seed_demo_data', True)
    monkeypatch.setattr(settings, 'demo_password', 'DemoTestOnly!12345')
    monkeypatch.setattr(settings, 'default_city_code', 'PUNE')
    await seed_demo_data()
    first = (await client.get('/api/v1/map/config')).json()
    assert first['city_name'] and first['is_demo']
    assert len(first['basemaps']) == 3
    city = first['city_id']
    before = (await client.get('/api/v1/map/summary', params={'city_id': city})).json()
    await seed_demo_data()
    after = (await client.get('/api/v1/map/summary', params={'city_id': city})).json()
    assert before == after
    assert after['demo_issues'] == 31
    assert after['recorded_issues'] == 0
    places = await client.get('/api/v1/map/places', params={'city_id': city})
    assert places.status_code == 200, places.text
    assert len(places.json()) == 17
    assert all(place['is_demo'] for place in places.json())
    reports = (await client.get('/api/v1/map/issues', params={'city_id': city})).json()
    assert reports['count'] == 31
    assert all(feature['properties']['is_demo'] for feature in reports['features'])
    hidden = await client.get('/api/v1/map/issues', params={'city_id': city, 'include_demo': 'false'})
    assert hidden.json()['count'] == 0


def test_mapbox_secret_token_is_rejected():
    with pytest.raises(ValidationError):
        Settings(mapbox_public_token='sk.never-publish-this')
