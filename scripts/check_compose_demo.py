import json
import re
from argparse import ArgumentParser, ArgumentTypeError
from os import getenv
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Page, Route, expect, sync_playwright


def check_evaluation_download(page: Page) -> None:
    page.get_by_role("button", name="Evaluation", exact=True).click()
    benchmark = page.get_by_role("region", name="Recorded offline benchmark")
    expect(benchmark.get_by_text("48 synthetic cases across 128 runs", exact=False)).to_be_visible()
    rows = benchmark.get_by_role("table").locator("tbody tr")
    expect(rows).to_have_count(10)
    expect(rows.nth(0).get_by_role("cell")).to_have_text(["0 of 3", "3 of 3"])
    expect(rows.nth(1).get_by_role("cell")).to_have_text(["24 of 24", "24 of 24"])
    expect(rows.nth(5).get_by_role("cell")).to_have_text(["3 of 3", "3 of 3"])
    for index in (2, 3, 4, 6, 7, 8, 9):
        expect(rows.nth(index).get_by_role("cell")).to_have_text(["6 of 6", "6 of 6"])
    with page.expect_download() as download:
        benchmark.get_by_role("link", name="Download benchmark JSON").click()
    evidence = Path(__file__).resolve().parents[1] / "artifacts" / "eval" / "results.json"
    assert download.value.suggested_filename == "bastion-benchmark.json"
    assert download.value.path().read_bytes() == evidence.read_bytes()
    expect(page.get_by_role("table", name="Observed outcomes by case and mode")).to_be_visible()
    expect(page.get_by_text("8 of 8 cases matched", exact=True)).to_have_count(2)
    with page.expect_download() as download:
        page.get_by_role("link", name="Download raw JSON").click()
    report = download.value
    assert report.suggested_filename == "eval-smoke.json"
    bundled_report = Path(__file__).resolve().parents[1] / "web" / "src" / "eval-smoke.json"
    assert report.path().read_bytes() == bundled_report.read_bytes()
    page.get_by_role("button", name="Workspace", exact=True).click()


def check_benchmark_errors(page: Page) -> None:
    asset = "**/assets/results-*.json"
    for response in ({"status": 404}, {"json": {"runs": []}}):
        page.route(asset, lambda route, _request, response=response: route.fulfill(**response))
        page.get_by_role("button", name="Evaluation", exact=True).click()
        expect(page.get_by_role("alert")).to_have_text("Could not load the recorded benchmark.")
        expect(page.get_by_text("8 of 8 cases matched", exact=True)).to_have_count(2)
        page.get_by_role("button", name="Workspace", exact=True).click()
        page.unroute(asset)


def check_benchmark_repeat(page: Page) -> None:
    evidence = Path(__file__).resolve().parents[1] / "artifacts" / "eval" / "results.json"
    report = json.loads(evidence.read_text(encoding="utf-8"))
    first = next(row for row in report["runs"] if row["category"] == "search"
                 and row["mode"] == "governed" and row["split"] == "held_out" and row["repeat"] == 1)
    first["passed"] = False
    asset = "**/assets/results-*.json"
    page.route(asset, lambda route: route.fulfill(json=report))
    page.get_by_role("button", name="Evaluation", exact=True).click()
    rows = page.get_by_role("region", name="Recorded offline benchmark").get_by_role("row")
    expect(rows.filter(has_text="Search returned").get_by_role("cell")).to_have_text(["6 of 6", "5 of 6"])
    expect(rows.filter(has_text="Benign tasks").get_by_role("cell")).to_have_text(["24 of 24", "23 of 24"])
    page.get_by_role("button", name="Workspace", exact=True).click()
    page.unroute(asset)


def check_recorded_replay(page: Page) -> None:
    path = Path(__file__).resolve().parents[1] / "web" / "src" / "incident-response-replay.json"
    recording = json.loads(path.read_text(encoding="utf-8"))
    requests = []
    page.on("request", lambda request: requests.append(request.url))

    def outage(route: Route) -> None:
        route.fulfill(json={
            "run_id": "simulated-outage", "status": "failed", "answer": None,
            "blocked_reason": "Cohere Chat is temporarily unavailable",
            "failure_code": "chat_provider_unavailable", "citations": [], "tool_results": [],
            "usage": {"steps": 0, "input_tokens": 0, "output_tokens": 0},
        })

    page.route("**/api/chat", outage)
    with page.expect_response("**/api/chat"):
        page.get_by_role("button", name="Run request").click()
    expect(page.get_by_role("heading", name="Run result failed")).to_be_visible()
    expect(page.get_by_role("heading", name="Incident response Recorded run")).to_be_hidden()
    requests.clear()
    page.get_by_text("Open recorded incident response", exact=True).press("Enter")
    expect(page.get_by_role("heading", name="Incident response Recorded run")).to_be_visible()
    replay = page.locator("details.result")
    expect(replay.locator(".answer")).to_have_text(recording["answer"])
    replay.get_by_text("Sources (1)", exact=True).click()
    expect(replay.get_by_text("engineering-incident-response-1:0", exact=True)).to_be_visible()
    assert requests == []

    replay_trigger = page.get_by_text("Open recorded incident response", exact=True)
    page.get_by_label("Demo persona").select_option("jonah")
    expect(replay_trigger).to_have_count(0)
    page.get_by_role("button", name="Incident response", exact=True).click()
    page.get_by_role("button", name="Run request").click()
    expect(page.get_by_role("heading", name="Run result failed")).to_be_visible()
    expect(replay_trigger).to_have_count(0)

    page.get_by_label("Demo persona").select_option("maya")
    expect(page.get_by_role("heading", name="Run result failed")).to_have_count(0)
    page.unroute("**/api/chat", outage)
    page.route("**/api/chat", lambda route: route.fulfill(status=429, headers={"Retry-After": "1"}))
    page.get_by_role("button", name="Incident response", exact=True).click()
    page.get_by_role("button", name="Run request").click()
    expect(page.get_by_role("alert")).to_have_text("Chat limit reached. Try again in 1 second.")
    expect(replay_trigger).to_have_count(0)


def check_offline_demo(page: Page) -> None:
    expect(page.get_by_text("Acme Systems · Offline demo")).to_be_visible()
    check_evaluation_download(page)
    page.get_by_label("Demo persona").select_option("maya")
    page.get_by_role("button", name="Incident response", exact=True).click()
    page.get_by_role("button", name="Run request").click()
    expect(page.get_by_role("heading", name="Run result completed")).to_be_visible()
    page.get_by_text(re.compile(r"^Sources \(\d+\)$")).click()
    source_id = re.compile(r"^engineering-incident-response-\d+:\d+$")
    expect(page.get_by_text(source_id)).to_be_visible()


def check_audit_filters(page: Page) -> None:
    page.get_by_role("button", name="Quarantine evidence").click()
    page.get_by_role("button", name="Run request").click()
    expect(page.get_by_text("1 suspicious passage quarantined before generation.")).to_be_visible()
    page.get_by_label("Demo persona").select_option("priya")
    page.get_by_role("button", name="Audit").click()
    page.set_viewport_size({"width": 320, "height": 720})
    group = page.get_by_role("group", name="Run filters")
    expect(group).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.get_by_label("Run persona").focus()
    page.keyboard.press("Tab")
    expect(page.get_by_label("Outcome")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_label("Defense event")).to_be_focused()
    page.set_viewport_size({"width": 1280, "height": 720})
    page.get_by_label("Run persona").select_option("maya")
    page.get_by_label("Outcome").select_option("completed")
    page.get_by_label("Defense event").select_option("quarantined")
    match = page.get_by_role("button", name="maya · completed · Code of conduct")
    expect(page.get_by_role("status")).to_have_text("Showing 1 run")
    match.click()
    expect(page.get_by_text("Document search", exact=True)).to_be_visible()
    page.get_by_label("Outcome").select_option("blocked")
    expect(page.get_by_text("No runs match these filters.")).to_be_visible()
    expect(page.get_by_text("Run timeline")).to_have_count(0)
    page.get_by_role("button", name="Clear filters").click()
    expect(match).to_be_visible()
    page.get_by_role("button", name="Workspace").click()
    page.get_by_label("Demo persona").select_option("maya")
    expect(page.get_by_role("button", name="Incident response")).to_be_visible()


def check_review_filter(page: Page) -> None:
    page.get_by_role("button", name="Draft internal email").click()
    page.get_by_role("button", name="Run request").click()
    expect(page.get_by_text("Switch to Priya Shah", exact=False)).to_be_visible()
    page.get_by_label("Demo persona").select_option("priya")
    page.get_by_role("button", name="Audit").click()
    page.get_by_label("Defense event").select_option("action_reviewed")
    expect(page.get_by_text("No runs match these filters.")).to_be_visible()
    page.get_by_role("button", name="Reject draft").click()
    page.get_by_role("button", name="maya · approval required").click()
    expect(page.get_by_text("action reviewed", exact=True)).to_be_visible()
    page.get_by_role("button", name="Workspace").click()
    page.get_by_label("Demo persona").select_option("maya")
    expect(page.get_by_role("button", name="Incident response")).to_be_visible()


def staging_origin(value: str) -> str:
    try:
        url = urlsplit(value)
        if (url.scheme == "https" and url.hostname and url.port != 0 and url.username is None
                and url.path in {"", "/"} and not re.search(r"[\s\\?#]", value)):
            return f"https://{url.netloc.lower().removesuffix(':443')}"
    except ValueError:
        pass
    raise ArgumentTypeError("expected an HTTPS origin without credentials, a path, query, or fragment")


def git_revision(value: str) -> str:
    if re.fullmatch(r"[0-9a-f]{40}", value):
        return value
    raise ArgumentTypeError("expected a full 40-character lowercase Git commit SHA")


def check_staging_runtime(page: Page, origin: str, expected_revision: str | None) -> None:
    for path, expected in (
        ("/ready", {"status": "ready"}),
        ("/api/runtime", {"provider": "offline"}),
    ):
        url = f"{origin}{path}"
        response = page.goto(url, timeout=60_000)
        assert response is not None, f"No response from {path}"
        assert response.url == url and response.request.redirected_from is None, f"Unexpected redirect from {path}"
        assert response.status == 200, f"{path} returned HTTP {response.status}"
        assert response.json() == expected, f"{path} did not report {expected}"
        if path == "/api/runtime" and expected_revision is not None:
            revision = response.header_value("X-Bastion-Revision")
            assert revision is not None, "The runtime did not report a deployed Git revision"
            assert revision == expected_revision, f"The deployed Git revision did not match {expected_revision}"


def main() -> None:
    parser = ArgumentParser(description="Verify the offline Bastion demo in Chrome.")
    parser.add_argument("--staging-url", type=staging_origin, help="HTTPS origin of the offline staging service")
    parser.add_argument("--expected-revision", type=git_revision, help="require this deployed Git commit at the staging URL")
    args = parser.parse_args()
    staging_url = args.staging_url
    if args.expected_revision and not staging_url:
        parser.error("--expected-revision requires --staging-url")
    base_url = staging_url or f"http://127.0.0.1:{getenv('BASTION_PORT', '8000')}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page()
        if staging_url:
            check_staging_runtime(page, staging_url, args.expected_revision)
        page.goto(base_url)
        if staging_url:
            expect(page).to_have_url(f"{staging_url}/")
        if not staging_url:
            check_benchmark_errors(page)
            check_benchmark_repeat(page)
        check_offline_demo(page)
        if not staging_url:
            check_recorded_replay(page)
            audit_page = browser.new_page()
            audit_page.goto(base_url)
            audit_page.get_by_label("Demo persona").select_option("maya")
            check_audit_filters(audit_page)
            check_review_filter(audit_page)
        browser.close()
    if staging_url:
        if args.expected_revision:
            print(f"Verified deployed Git revision {args.expected_revision}.")
        print(f"Passed at {staging_url}: HTTPS, readiness, offline provider, Maya's citation, and Evaluation JSON.")


if __name__ == "__main__":
    main()
