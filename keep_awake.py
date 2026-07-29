"""
Houdt de Vastgoed Parels-app wakker op Streamlit Community Cloud.

Streamlit laat een app na 12 uur zonder bezoek in slaap vallen. Dat meet
het aan echte bezoekers: een gewone HTTP-request haalt alleen de lege
React-schil op en opent nooit de websocket waar het om draait. Ook het
slaapscherm zelf wordt pas ná die verbinding getekend, dus met curl valt
niet eens vast te stellen óf de app slaapt.

Daarom opent dit script de pagina in een echte (headless) browser. Dat is
precies wat een bezoeker doet. Slaapt de app toch, dan klikt het script de
wekknop aan, zodat de app zichzelf herstelt zonder dat iemand iets merkt.

Draait elke 8 uur via .github/workflows/keep-awake.yml.
"""
import sys

from playwright.sync_api import sync_playwright

APP_URL = "https://vastgoed-parels.streamlit.app/"

# Tekst op het hibernatiescherm van Streamlit Cloud (geverifieerd tegen het
# echte scherm); hoofdletterongevoelig, want de bewoording kan veranderen
SLAAP_MARKERS = ["get this app back up", "has gone to sleep", "zzzz"]

RENDER_MS = 8_000       # React de pagina laten tekenen na het laden
VERBLIJF_MS = 20_000    # websocket even open houden, anders telt het bezoek mogelijk niet
WEK_SECONDEN = 150      # zo lang wachten tot een gewekte app draait


def paginatekst(pagina) -> str:
    """
    Alle zichtbare tekst, uit elk frame. Nodig omdat het slaapscherm in het
    buitenste document staat, terwijl de draaiende app juist in een genest
    iframe zit — één frame bekijken geeft dus het verkeerde antwoord.
    """
    stukken = []
    for frame in pagina.frames:
        try:
            stukken.append(frame.inner_text("body") or "")
        except Exception:
            continue  # frame net weggevallen of niet leesbaar
    return "\n".join(stukken).lower()


def slaapt(pagina) -> bool:
    tekst = paginatekst(pagina)
    return any(marker in tekst for marker in SLAAP_MARKERS)


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pagina = browser.new_page()
        try:
            # Bewust niet "networkidle": de pagina laadt analytics- en
            # statusscripts die de verbinding lang bezet kunnen houden
            pagina.goto(APP_URL, wait_until="domcontentloaded", timeout=90_000)
            pagina.wait_for_timeout(RENDER_MS)
        except Exception as fout:
            print(f"FOUT: app niet bereikbaar — {fout}")
            browser.close()
            return 1

        status = "was al wakker"
        if slaapt(pagina):
            print("App sliep — wekknop aanklikken...")
            try:
                pagina.get_by_role(
                    "button", name="Yes, get this app back up!"
                ).click(timeout=15_000)
            except Exception:
                # Op het slaapscherm staat precies één knop
                pagina.click("button", timeout=15_000)

            status = "wekken mislukt"
            for _ in range(WEK_SECONDEN // 5):
                pagina.wait_for_timeout(5_000)
                if not slaapt(pagina):
                    status = "sliep, is gewekt"
                    break

        pagina.wait_for_timeout(VERBLIJF_MS)
        herkend = "vastgoed parels" in paginatekst(pagina)
        print(f"Bezoek afgerond: {status} · app herkend: {'ja' if herkend else 'nee'}")
        browser.close()
        return 1 if status == "wekken mislukt" else 0


if __name__ == "__main__":
    sys.exit(main())
