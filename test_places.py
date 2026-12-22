import places


def test_every_country_and_its_states():
    countries = places.countries()
    assert len(countries) > 240 and "United States" in countries and "India" in countries
    us = places.states("United States")
    assert "Texas" in us and "California" in us
    assert "Karnataka" in places.states("India")
    assert places.states("") == [] and places.states("Nowhere") == []
