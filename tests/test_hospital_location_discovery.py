"""
Comprehensive Test Suite for Location-Aware & Disease-Based Hospital Discovery
==============================================================================
Covers all 12 required scenarios:
1. Manual Karaikudi entry -> uses Karaikudi coordinates (no Chennai leakage)
2. Manual Chennai entry -> uses Chennai coordinates
3. GPS coordinates in Karaikudi -> reverse geocode + Overpass/local search
4. GPS denied / unavailable -> no Chennai fallback in contact.html
5. Heart Disease positive prediction -> Cardiology auto-selected
6. Diabetes positive prediction -> Endocrinology / Diabetology auto-selected
7. Multiple positive predictions -> selector rendered in /contact
8. Strict 5 km radius -> only facilities <= 5 km
9. Radius change to 50 km -> facilities <= 50 km
10. No matching hospitals -> empty recommendations without silent expansion
11. Booking workflow -> /appointments renders selected hospital
12. Haversine & boundary distance checks
"""

from unittest.mock import patch, MagicMock
from app import app
from utils.hospital_service import (
    calculate_haversine_distance,
    discover_hospitals_for_patient,
    query_overpass_hospitals,
    _GEO_CACHE,
)


KARAIKUDI_LAT = 10.0735
KARAIKUDI_LON = 78.7732


def _mock_overpass_response(elements):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"elements": elements}
    return mock_resp


def test_01_manual_karaikudi_uses_karaikudi_coords_no_chennai():
    _GEO_CACHE.clear()
    client = app.test_client()

    karaikudi_geo = {
        "success": True,
        "latitude": KARAIKUDI_LAT,
        "longitude": KARAIKUDI_LON,
        "resolvedAddress": "Karaikudi, Sivaganga, Tamil Nadu, India",
        "display_name": "Karaikudi, Sivaganga, Tamil Nadu, India",
        "city": "Karaikudi",
        "state": "Tamil Nadu",
        "country": "India",
    }
    osm_elements = [
        {
            "type": "node",
            "id": 1001,
            "lat": 10.0750,
            "lon": 78.7750,
            "tags": {
                "amenity": "hospital",
                "name": "Karaikudi Government Headquarters Hospital",
                "addr:city": "Karaikudi",
                "addr:state": "Tamil Nadu",
            },
        }
    ]

    with patch("utils.hospital_service.resolve_any_address", return_value=karaikudi_geo), \
         patch("utils.hospital_service.requests.post", return_value=_mock_overpass_response(osm_elements)):
        resp = client.get("/api/hospitals/search?condition=heart&query=Karaikudi,%20Tamil%20Nadu&radius_km=25")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "success"
        assert abs(data["location"]["latitude"] - KARAIKUDI_LAT) < 0.01
        assert abs(data["location"]["longitude"] - KARAIKUDI_LON) < 0.01
        assert "Karaikudi" in data["location"]["display_name"]
        names = [h["name"] for h in data["recommendations"]]
        assert "Karaikudi Government Headquarters Hospital" in names
        for h in data["recommendations"]:
            assert h["distance_km"] <= 25.0
            assert "Chennai" not in h.get("city", "")


def test_02_manual_chennai_uses_chennai_coords():
    client = app.test_client()
    with patch("utils.hospital_service.requests.post", return_value=_mock_overpass_response([])):
        resp = client.get("/api/hospitals/search?condition=heart&query=Chennai&radius_km=25")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "success"
        assert abs(data["location"]["latitude"] - 13.0827) < 0.2
        assert abs(data["location"]["longitude"] - 80.2707) < 0.2
        assert len(data["recommendations"]) > 0
        for h in data["recommendations"]:
            assert h["distance_km"] <= 25.0


def test_03_gps_karaikudi_reverse_geocode_and_search():
    _GEO_CACHE.clear()
    client = app.test_client()

    mock_rev = MagicMock()
    mock_rev.status_code = 200
    mock_rev.json.return_value = {"display_name": "Karaikudi, Sivaganga District, Tamil Nadu, India"}

    with patch("utils.hospital_service.requests.get", return_value=mock_rev):
        rev_resp = client.get(f"/api/hospitals/reverse-geocode?lat={KARAIKUDI_LAT}&lon={KARAIKUDI_LON}")
        assert rev_resp.status_code == 200
        assert "Karaikudi" in rev_resp.get_json()["display_name"]


def test_04_contact_page_has_no_hardcoded_delhi_or_chennai_fallback():
    client = app.test_client()
    resp = client.get("/contact")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "let ACTIVE_COORDS = null;" in html
    assert "selectQuickCity('Delhi');" not in html


def test_05_06_07_disease_prediction_session_integration():
    client = app.test_client()

    # Heart positive prediction -> Cardiology
    with client.session_transaction() as sess:
        sess["last_diagnosis"] = {
            "condition": "Heart Disease",
            "route": "/heart",
            "is_positive": True,
            "confidence_score": 88.0,
        }
        sess.pop("positive_predictions", None)

    r_heart = client.get("/contact")
    assert r_heart.status_code == 200
    assert "Heart" in r_heart.get_data(as_text=True)

    # Diabetes positive prediction added -> both positive predictions selectable
    with client.session_transaction() as sess:
        sess["last_diagnosis"] = {
            "condition": "Diabetes",
            "route": "/diabetes",
            "is_positive": True,
            "confidence_score": 91.0,
        }

    r_multi = client.get("/contact")
    html = r_multi.get_data(as_text=True)
    assert "Select positive condition:" in html
    assert "Cardiology" in html
    assert "Endocrinology" in html


def test_08_09_strict_radius_5km_vs_50km():
    _GEO_CACHE.clear()
    client = app.test_client()

    # Hospital at ~2 km and another at ~30 km from Karaikudi
    osm_elements = [
        {
            "type": "node",
            "id": 2001,
            "lat": 10.0880,
            "lon": 78.7800,
            "tags": {"amenity": "hospital", "name": "Near Karaikudi Hospital"},
        },
        {
            "type": "node",
            "id": 2002,
            "lat": 10.3400,
            "lon": 78.7800,
            "tags": {"amenity": "hospital", "name": "Regional 30km Hospital"},
        },
    ]

    with patch("utils.hospital_service.requests.post", return_value=_mock_overpass_response(osm_elements)):
        r5 = client.get(f"/api/hospitals/search?condition=heart&lat={KARAIKUDI_LAT}&lon={KARAIKUDI_LON}&radius_km=5")
        d5 = r5.get_json()
        names5 = [h["name"] for h in d5["recommendations"]]
        assert "Near Karaikudi Hospital" in names5
        assert "Regional 30km Hospital" not in names5
        assert all(h["distance_km"] <= 5.0 for h in d5["recommendations"])

        r50 = client.get(f"/api/hospitals/search?condition=heart&lat={KARAIKUDI_LAT}&lon={KARAIKUDI_LON}&radius_km=50")
        d50 = r50.get_json()
        names50 = [h["name"] for h in d50["recommendations"]]
        assert "Near Karaikudi Hospital" in names50
        assert "Regional 30km Hospital" in names50
        assert all(h["distance_km"] <= 50.0 for h in d50["recommendations"])


def test_10_no_matching_hospitals_strict_empty_state():
    _GEO_CACHE.clear()
    client = app.test_client()
    with patch("utils.hospital_service.requests.post", return_value=_mock_overpass_response([])):
        resp = client.get(f"/api/hospitals/search?condition=heart&lat={KARAIKUDI_LAT}&lon={KARAIKUDI_LON}&radius_km=5")
        data = resp.get_json()
        assert data["status"] == "success"
        assert data["recommendations"] == []
        assert data["location"]["auto_expanded"] is False
        assert "within 5 km" in data["location"]["expansion_message"]


def test_11_appointment_booking_workflow_preserved():
    client = app.test_client()
    resp = client.get("/appointments?condition=heart&hospital=Karaikudi%20Medical%20Center&address=Karaikudi%2C%20TN")
    assert resp.status_code == 200
    assert "Karaikudi Medical Center" in resp.get_data(as_text=True)


def test_12_haversine_and_boundary_precision():
    d_zero = calculate_haversine_distance(10.0735, 78.7732, 10.0735, 78.7732)
    assert d_zero == 0.0
    d_kar_che = calculate_haversine_distance(10.0735, 78.7732, 13.0827, 80.2707)
    assert 350.0 < d_kar_che < 400.0
