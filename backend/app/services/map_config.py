"""Public basemap configuration. Only a deliberately public Mapbox token is exposed."""
from app.core.config import Settings

OSM_ATTRIBUTION = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
ESRI_ATTRIBUTION = 'Tiles © Esri — Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community'


def basemaps(settings: Settings) -> list[dict]:
    street = {
        "id": "streets", "name": "Streets", "imagery": False,
        "layers": [{"url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png", "attribution": OSM_ATTRIBUTION, "max_zoom": 19}],
    }
    result = [street]
    if settings.map_satellite_enabled:
        imagery = {"url": "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", "attribution": ESRI_ATTRIBUTION, "max_zoom": 19}
        labels = {"url": "https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}", "attribution": 'Labels © Esri, HERE, Garmin, OpenStreetMap contributors, and the GIS user community', "max_zoom": 19}
        result.extend([
            {"id": "satellite", "name": "Satellite", "imagery": True, "layers": [imagery]},
            {"id": "hybrid", "name": "Hybrid", "imagery": True, "layers": [imagery, labels]},
        ])
    if settings.mapbox_public_token:
        from urllib.parse import quote
        token = quote(settings.mapbox_public_token, safe="")
        for key, name, style, imagery in [
            ("mapbox-streets", "Mapbox streets", "streets-v12", False),
            ("mapbox-satellite", "Mapbox satellite", "satellite-streets-v12", True),
        ]:
            result.append({"id": key, "name": name, "imagery": imagery, "layers": [{
                "url": f"https://api.mapbox.com/styles/v1/mapbox/{style}/tiles/256/{{z}}/{{x}}/{{y}}?access_token={token}",
                "attribution": f'© <a href="https://www.mapbox.com/about/maps/">Mapbox</a> {OSM_ATTRIBUTION} <a href="https://apps.mapbox.com/feedback/">Improve this map</a>',
                "max_zoom": 22,
            }]})
    return result
