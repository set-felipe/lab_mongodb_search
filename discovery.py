from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()

    def log_response(response):
        if response.request.resource_type in {"xhr", "fetch"}:
            print(response.status, response.request.method, response.url)

    page.on("response", log_response)
    page.goto("https://pncp.gov.br/app/editais?pagina=1", wait_until="networkidle")
    browser.close()