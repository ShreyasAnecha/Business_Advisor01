import pytest
from fastapi.testclient import TestClient

from udyog import ai, analysis, samples, schemes
from udyog.api import create_app
from udyog.storage import Store

PROFILE = {"activity": "services", "udyam": True, "women_sc_st": False, "new_venture": False, "need": 0}


@pytest.fixture(scope="module")
def results():
    from udyog.config import load_config
    out = {}
    for item in samples.catalogue():
        full = samples.load(item["id"])
        f = full["files"]["financials"]
        mapping = analysis.preview(f["filename"], f["content_b64"], load_config())["suggested_mapping"]
        out[item["id"]] = analysis.run(f["filename"], f["content_b64"], mapping, full["options"], load_config())
    return out


def match(result, **profile):
    out = schemes.suggest(ai.read_analysis(result), {**PROFILE, **profile})
    return {i["id"]: i for i in out["items"]}, out


def test_every_match_has_a_reason_and_a_secure_link(results):
    for result in results.values():
        for activity in schemes.ACTIVITIES:
            for new in (False, True):
                items, _ = match(result, activity=activity, new_venture=new, women_sc_st=new, udyam=new, need=1_500_000)
                assert all(i["why"] and i["link"].startswith("https://") for i in items.values())


def test_size_limits_include_the_limit_itself():
    assert schemes.business_size(10 * schemes.CRORE) == "Micro"
    assert schemes.business_size(10 * schemes.CRORE + 1) == "Small"
    assert schemes.business_size(501 * schemes.CRORE) == "Above the MSME limits"


def test_mudra_follows_the_amount(results):
    status = lambda need: match(results["techfix_services"], need=need)[0]["mudra"]
    assert "Shishu" in " ".join(status(50_000)["why"])
    assert "Kishore" in " ".join(status(50_001)["why"])
    assert status(600_000)["status"] == "may_fit" and "Tarun," in " ".join(status(600_000)["why"])
    assert status(1_200_000)["status"] == "check" and "repaid a Tarun loan" in status(1_200_000)["confirm"][0]
    assert status(2_000_001)["status"] == "no"


def test_weak_cash_flow_never_gives_a_clean_loan_match(results):
    items, out = match(results["annapurna_foods"], need=800_000)
    assert items["mudra"]["status"] == "check" and "Take care" in " ".join(items["mudra"]["why"])
    assert items["treds"]["status"] == "no"  # its cash gap comes from losses, not from late customers
    loss = ai.read_analysis(results["annapurna_foods"])
    loss.frame["expenses"] = loss.frame.revenue * 2
    out = {i["id"]: i for i in schemes.suggest(loss, PROFILE)["items"]}
    assert out["mudra"]["status"] == out["cgtmse"]["status"] == "no"


def test_slow_collections_point_to_payment_help(results):
    items, out = match(results["deccan_auto"], activity="manufacturing")
    assert out["figures"]["collected"] < schemes.LATE_COLLECTION
    assert items["treds"]["status"] == items["delayed"]["status"] == "may_fit"
    assert match(results["deccan_auto"], activity="manufacturing", udyam=False)[0]["delayed"]["status"] == "check"
    assert match(results["deccan_auto"], activity="trading")[0]["delayed"]["status"] == "no"


def test_new_venture_rules_and_closed_schemes(results):
    items, _ = match(results["techfix_services"], new_venture=True, women_sc_st=True, need=1_500_000)
    assert items["standup"]["status"] in ("may_fit", "check")
    assert match(results["techfix_services"], women_sc_st=True, need=1_500_000)[0]["standup"]["status"] == "no"
    assert match(results["techfix_services"], new_venture=True, women_sc_st=True, need=1_000_000)[0]["standup"]["status"] == "no"
    assert items["pmegp"]["status"] == "closed" and "pmfme" not in items
    assert match(results["techfix_services"], activity="food_processing")[0]["pmfme"]["status"] == "closed"


def test_route_needs_sign_in_and_valid_answers(tmp_path, config, results):
    client = TestClient(create_app(Store(tmp_path / "s.sqlite", {**config["security"], "pbkdf2_iterations": 1000})))
    body = {"analysis": results["deccan_auto"], "profile": PROFILE}
    assert client.post("/api/tools/schemes", json=body).status_code == 401
    client.post("/api/auth/demo")
    assert client.post("/api/tools/schemes", json=body).json()["checked_on"] == schemes.CHECKED_ON
    assert client.post("/api/tools/schemes", json={**body, "analysis": {}}).status_code == 400
    assert client.post("/api/tools/schemes", json={**body, "profile": {**PROFILE, "need": -1}}).status_code == 422
