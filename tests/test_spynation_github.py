import responses

from sources import spynation_github


@responses.activate
def test_scrape_json(load_json):
    body = load_json("spynation_companies.json")
    responses.add(
        responses.GET,
        spynation_github.COMPANIES_JSON_URL,
        json=body,
        status=200,
    )

    companies = spynation_github.scrape()
    assert len(companies) == 2
    assert companies[0]["name"] == "SpyCo One"
    assert companies[0]["source"] == "spynation_github"
    assert companies[1]["linkedin_id"] == "spyco-two"
