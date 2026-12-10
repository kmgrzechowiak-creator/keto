#!/usr/bin/env python3
"""Generator ebooka „Desery bez cukru" (A5, PDF).

Z danych w przepisy.py składa index.html (strony A5 ze stylami z ebook.css), a z flagą --pdf
drukuje go do pliku PDF przez Chrome/Chromium.

  python3 _src/ebooki/desery-bez-cukru/build.py --pdf          # wersja próbna (z oznaczeniami szkicu)
  python3 _src/ebooki/desery-bez-cukru/build.py --pdf --final  # bez oznaczeń szkicu, po przetestowaniu przepisów

Zmienna środowiskowa CHROME wskazuje przeglądarkę, jeśli nie zostanie znaleziona sama.
Czcionki i zdjęcia pochodzą z katalogu assets/ strony. Katalog _src nie jest publikowany (netlify.toml),
więc ebook nie trafia do sieci, dopóki sam go gdzieś nie wgrasz.
"""
import glob
import html as htmllib
import os
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from przepisy import ODZYWCZA, PRZEPISY  # noqa: E402

FINAL = "--final" in sys.argv
DRAFT = not FINAL
TITLE = "Desery bez cukru"
PDF_NAME = "Desery-bez-cukru.pdf" if FINAL else "Desery-bez-cukru-wersja-probna.pdf"
IMG = "../../../assets/img/scene/"

EAR = ('<path d="M24 41V19" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round"/>'
       '<ellipse cx="24" cy="12" rx="3.2" ry="5.8"/>'
       '<ellipse cx="17.6" cy="18.6" rx="3" ry="5.4" transform="rotate(-38 17.6 18.6)"/>'
       '<ellipse cx="30.4" cy="18.6" rx="3" ry="5.4" transform="rotate(38 30.4 18.6)"/>'
       '<ellipse cx="17.8" cy="27.6" rx="3" ry="5.4" transform="rotate(-38 17.8 27.6)"/>'
       '<ellipse cx="30.2" cy="27.6" rx="3" ry="5.4" transform="rotate(38 30.2 27.6)"/>'
       '<ellipse cx="19" cy="35.6" rx="2.6" ry="4.6" transform="rotate(-38 19 35.6)"/>'
       '<ellipse cx="29" cy="35.6" rx="2.6" ry="4.6" transform="rotate(38 29 35.6)"/>')

LOGO = ('<svg class="logo" viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="24" class="logo-bg"/>'
        '<circle cx="24" cy="24" r="21" fill="none" stroke="#FFF8EA" stroke-width="1.2" stroke-dasharray="2.4 2.4" opacity=".75"/>'
        f'<g fill="#FFF8EA" style="color:#FFF8EA">{EAR}</g></svg>')

CAMERA = ('<svg class="cam" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8.5h3l1.6-2.5h6.8L17 8.5h3a1 1 0 0 1 1 1V18a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9.5a1 1 0 0 1 1-1z"/>'
          '<circle cx="12" cy="13.5" r="3.6"/></svg>')


def seal(pid, text, center, fill="#F4CB5F", textfill="#3A281D"):
    return (f'<svg viewBox="0 0 140 140" aria-hidden="true"><defs><path id="{pid}" d="M70 70 m-52 0 a52 52 0 1 1 104 0 a52 52 0 1 1 -104 0"/></defs>'
            f'<circle cx="70" cy="70" r="67" fill="{fill}" stroke="#3A281D" stroke-width="2.5"/>'
            '<circle cx="70" cy="70" r="39" fill="none" stroke="#3A281D" stroke-width="1.5" stroke-dasharray="3 3"/>'
            f'<text font-family="Literata, serif" font-weight="800" font-size="12.5" fill="{textfill}">'
            f'<textPath href="#{pid}" textLength="318" lengthAdjust="spacing">{text}</textPath></text>{center}</svg>')


SEAL_EAR = f'<g transform="translate(70 71) scale(0.72) translate(-24 -26)" fill="#3A281D" style="color:#3A281D">{EAR}</g>'
SEAL_SUGAR = seal("ring-cover", "BEZ CUKRU • KETO • RODZINNIE •", SEAL_EAR)


def nbsp(fragment):
    """Twarda spacja po jednoliterowych spójnikach, tylko w tekście (nie w znacznikach)."""
    parts = re.split(r"(<script.*?</script>|<style.*?</style>|<[^>]+>)", fragment, flags=re.S)
    for i, part in enumerate(parts):
        if part.startswith("<"):
            continue
        part = re.sub(r"(^|[\s(„\"])([IiWwZzOoUuAa]) (?=\S)", r"\1\2&nbsp;", part)
        parts[i] = re.sub(r"(\d) (g|ml|min|h|kg|cm|mm|kcal|°C)\b", r"\1&nbsp;\2", part)
    return "".join(parts)


def esc(s):
    return htmllib.escape(s, quote=False)


def liczby(x, dec=0):
    s = f"{x:.{dec}f}".replace(".", ",")
    return s


def makra(r):
    kcal = bialko = tluszcz = wegle = 0.0
    for sk in r["skladniki"]:
        if sk[0] == "GRUPA":
            continue
        _, _, g, klucz = sk
        k, b, t, w = ODZYWCZA[klucz]
        kcal += g * k / 100
        bialko += g * b / 100
        tluszcz += g * t / 100
        wegle += g * w / 100
    n = r["porcje"]
    kcal, bialko, tluszcz, wegle = (v / n for v in (kcal, bialko, tluszcz, wegle))
    return {
        "kcal": int(round(kcal / 5.0) * 5),
        "bialko": round(bialko),
        "tluszcz": round(tluszcz),
        "wegle": round(wegle, 1) if wegle < 10 else round(wegle),
    }


# ---------- Strony ----------

def folio(n):
    return f'<footer class="folio">{n}</footer>'


def running():
    return f'<header class="run"><span>{TITLE}</span><span>KetoBoomers</span></header>'


def page(cls, body):
    return f'<section class="page {cls}">\n{body}\n</section>\n'


def page_cover():
    draft = '<span class="draft-stamp">wersja próbna</span>' if DRAFT else ""
    return page("cover", f'''<div class="awning" aria-hidden="true"></div>
<div class="brand">{LOGO}<span class="brand-text"><span class="brand-name">KetoBoomers</span><span class="brand-sub">Rodzinna piekarnia keto</span></span></div>
<p class="note cover-note">ebook · 10 przepisów</p>
<h1>Desery<br><em>bez cukru</em></h1>
<p class="cover-sub">Słodkie chwile przy rodzinnym stole, bez cukru dodanego i bez kombinowania.</p>
<div class="gingham cover-gingham" aria-hidden="true"></div>
<figure class="print cover-print">
  <div class="frame"><img src="{IMG}cake-1600.jpg" alt="Kawałek sernika z malinami (wizualizacja)"></div>
  <figcaption>sernik z malinami</figcaption>
</figure>
<div class="seal cover-seal" aria-hidden="true">{SEAL_SUGAR}</div>
<div class="cover-band"><span>ketoboomers.pl</span>{draft}</div>''')


def page_intro(n):
    draft = ""
    if DRAFT:
        draft = ('<div class="draftbox"><b>Wersja próbna.</b> Przepisy oparto na typowych proporcjach dla deserów keto, ale nie zostały jeszcze '
                 'przetestowane w kuchni. Wartości odżywcze są wyliczone z tabel składników, a nie zmierzone. '
                 'Przed publikacją każdy przepis należy upiec, zważyć i przeliczyć.</div>')
    return page("intro", f'''{running()}
<p class="note">słodko, ale po ludzku</p>
<h2>Zanim zaczniesz</h2>
<p>Deser po rodzinnym obiedzie to jeden z tych drobiazgów, za którymi na keto tęskni się najbardziej. Dobra wiadomość: da się go zrobić bez cukru dodanego i bez trudnych składników. W tej książeczce znajdziesz dziesięć deserów: na zimno, pieczonych i mrożonych, na co dzień i na święta.</p>
<p>Każdy przepis opisaliśmy tak, jakbyśmy stali obok Ciebie w kuchni: z czasem, poziomem trudności, listą składników i wskazówką, co zrobić, gdy coś pójdzie nie tak.</p>
<div class="box">
  <h3>Jak czytać przepisy</h3>
  <ul class="ticks">
    <li><b>Czas i trudność</b> są na pierwszej stronie każdego przepisu, więc od razu wiesz, czy zdążysz przed gośćmi.</li>
    <li><b>Węglowodany przyswajalne</b> to węglowodany po odjęciu błonnika i erytrytolu. Maliny, mleko i śmietanka mają trochę naturalnych cukrów i liczymy je uczciwie.</li>
    <li><b>Porcja</b> jest rozsądna, nie miniaturowa. Jeśli liczysz węglowodany, dopasuj ją do swojego planu.</li>
  </ul>
</div>
{draft}
<p class="fine">Przepisy nie zastępują porady lekarza ani dietetyka. Przy cukrzycy, insulinooporności lub innej chorobie przewlekłej zmianę diety skonsultuj ze specjalistą.</p>
{folio(n)}''')


def strona_przepisu(i):
    return 5 + 2 * i


def page_toc(n):
    rows = []
    for i, r in enumerate(PRZEPISY):
        rows.append(f'<li><span class="toc-num">{i + 1}</span><span class="toc-title"><b>{esc(r["tytul"])}</b>'
                    f'<small>{esc(r["kategoria"])} · {esc(r["czas"][0][1])}</small></span>'
                    f'<span class="toc-dots"></span><span class="toc-page">{strona_przepisu(i)}</span></li>')
    return page("toc", f'''{running()}
<p class="note">co dziś upieczemy?</p>
<h2>Spis treści</h2>
<ol class="toc-list">{"".join(rows)}</ol>
<p class="toc-extra"><span>Spiżarnia, czyli czym słodzimy</span><span class="toc-dots"></span><span class="toc-page">4</span></p>
{folio(n)}''')


def page_pantry(n):
    return page("pantry", f'''{running()}
<p class="note">krótki przewodnik po spiżarni</p>
<h2>Czym słodzimy i czym zastępujemy mąkę</h2>
<div class="cols2">
  <div>
    <h3>Słodziki</h3>
    <dl>
      <dt>Erytrytol: nasz wybór</dt>
      <dd>Nie podnosi poziomu glukozy i ma prawie zero kalorii. Daje lekki chłód w smaku, a w dużych ilościach może drażnić jelita, więc zacznij od mniejszej ilości. Do kremów i lodów użyj wersji w proszku albo zmiel go na pył.</dd>
      <dt>Stewia i mieszanki z erytrytolem</dt>
      <dd>Słodzą mocniej niż cukier, a siła zależy od producenta. Czytaj etykietę i słodź stopniowo, próbując masę.</dd>
      <dt>Ksylitol: u nas bez niego</dt>
      <dd>Jest dla psów silnie trujący. Jeśli w domu jest pies, zostaw go w sklepie.</dd>
      <dt>Miód, syropy, daktyle</dt>
      <dd>To też cukry, więc w deserach keto ich nie używamy.</dd>
    </dl>
  </div>
  <div>
    <h3>Mąki i dodatki</h3>
    <dl>
      <dt>Mąka migdałowa</dt>
      <dd>Podstawa większości przepisów. Wybieraj drobną, jasną (blanszowaną).</dd>
      <dt>Mąka kokosowa</dt>
      <dd>Chłonie bardzo dużo płynu. Nie zamieniaj jej 1:1 z migdałową, bo zwykle potrzeba jej kilka razy mniej.</dd>
      <dt>Kakao</dt>
      <dd>Kupuj naturalne, bez cukru. Sprawdź skład na opakowaniu.</dd>
      <dt>Żelatyna</dt>
      <dd>Do deserów na zimno. Namocz w zimnej wodzie, rozpuść w ciepłym płynie i nie gotuj.</dd>
    </dl>
  </div>
</div>
<div class="box">
  <h3>Kilka zasad kuchennych</h3>
  <ul class="ticks">
    <li>Jajka mają rozmiar M i temperaturę pokojową, a śmietanka i mascarpone do ubijania są dobrze schłodzone.</li>
    <li>Piekarnik ustawiamy na góra-dół. Przy termoobiegu obniż temperaturę o 10°C. Każdy piekarnik jest inny, więc zajrzyj do wypieku 3 minuty przed czasem.</li>
    <li>Desery z nabiałem i jajkami trzymaj w lodówce i zjedz w ciągu 2–3 dni.</li>
  </ul>
</div>
{folio(n)}''')


def tagi(r):
    items = "".join(f'<li><b>{esc(k)}</b><span class="blank">{esc(v)}</span></li>' for k, v in r["czas"])
    return f'<ul class="tags" aria-label="Informacje o przepisie">{items}</ul>'


def zdjecie(r):
    if r["zdjecie"]:
        fn, alt = r["zdjecie"]
        return (f'<figure class="print recipe-print"><div class="frame"><img src="{IMG}{fn}" alt="{esc(alt)}"></div>'
                '<figcaption>wizualizacja</figcaption></figure>')
    return (f'<figure class="print recipe-print slot"><div class="frame">{CAMERA}<span>Miejsce na zdjęcie<br>gotowego deseru</span></div></figure>')


def skladniki(r):
    out = []
    for sk in r["skladniki"]:
        if sk[0] == "GRUPA":
            out.append(f'<li class="grp">{esc(sk[1])}</li>')
        else:
            nazwa, ilosc = sk[0], sk[1]
            out.append(f'<li><b>{esc(ilosc)}</b> {esc(nazwa)}</li>')
    return "".join(out)


def rozmiar_a(r):
    """Przepisy z bardzo długą listą składników dostają ciaśniejszy układ."""
    pozycje = sum(1 for sk in r["skladniki"] if sk[0] != "GRUPA")
    grupy = sum(1 for sk in r["skladniki"] if sk[0] == "GRUPA")
    return " tight" if pozycje + 2 * grupy >= 19 else ""


# Warianty wielkości strony z krokami: (klasa CSS, czcionka kroków pt, odstęp między krokami mm,
# czcionka uwagi pt, odstęp nad uwagą mm). Wybieramy największy, który mieści się na stronie.
WARIANTY_B = [
    ("roomy", 10.6, 5.2, 9.6, 10),
    ("medium", 10.0, 4.4, 9.2, 9),
    ("", 9.5, 3.6, 8.8, 8),
    ("snug", 9.1, 2.8, 8.4, 6),
]


def wysokosc_b(r, wariant):
    """Szacunek wysokości (mm) strony z krokami, z zapasem (rzeczywista jest o kilka mm mniejsza)."""
    import math
    _, pt, odstep, pt_uwagi, nad_uwaga = wariant
    mm = pt * 0.3528
    znakow = 108 / (mm * 0.52)                      # znaków w wierszu przy szerokości kolumny 108 mm
    wiersze = sum(math.ceil(len(k) / znakow) for k in r["kroki"])
    kroki = wiersze * mm * 1.5 + (len(r["kroki"]) - 1) * odstep
    uwaga = math.ceil(len(r["uwaga"]) / (108 / (pt_uwagi * 0.3528 * 0.52))) * 4.8
    return 17 + 14 + kroki + nad_uwaga + 14 + uwaga + 5 + 24


def rozmiar_b(r):
    """Wybiera wariant układu strony z krokami (większa czcionka, gdy kroki są krótkie)."""
    for w in WARIANTY_B:
        if wysokosc_b(r, w) <= 186:
            return f" {w[0]}" if w[0] else ""
    return " snug"


def page_recipe_a(i, r, n):
    return page("rec-a" + rozmiar_a(r), f'''{running()}
<div class="head">
  <span class="num">{i + 1}</span>
  <div class="titles">
    <span class="stamp">{esc(r["kategoria"])}</span>
    <h2>{esc(r["tytul"])}</h2>
    <p class="hand">{esc(r["haslo"])}</p>
  </div>
</div>
<p class="lead">{esc(r["opis"])}</p>
<div class="row">
  {zdjecie(r)}
  {tagi(r)}
</div>
<aside class="ingr">
  <h3>Składniki <small>{esc(r["forma"])}</small></h3>
  <ul>{skladniki(r)}</ul>
  <p class="allerg"><b>Alergeny:</b> {esc(r["alergeny"])}</p>
</aside>
{folio(n)}''')


def page_recipe_b(i, r, n):
    m = makra(r)
    kroki = "".join(f"<li><p>{esc(k)}</p></li>" for k in r["kroki"])
    return page("rec-b" + rozmiar_b(r), f'''{running()}
<div class="steps-head"><span class="num sm">{i + 1}</span><div><span class="kicker">Przygotowanie</span><h3>{esc(r["tytul"])}</h3></div></div>
<ol class="steps">{kroki}</ol>
<aside class="tip">
  <p class="tip-title">Jeśli coś pójdzie nie tak</p>
  <p>{esc(r["uwaga"])}</p>
</aside>
<div class="nutri">
  <div class="nutri-h"><b>Na porcję</b> <span>(1 z {r["porcje"]}), wartości szacunkowe</span></div>
  <table>
    <thead><tr><th scope="col">Węglowodany przyswajalne</th><th scope="col">Białko</th><th scope="col">Tłuszcz</th><th scope="col">Kalorie</th></tr></thead>
    <tbody><tr><td>{liczby(m["wegle"], 1 if m["wegle"] < 10 else 0)} g</td><td>{m["bialko"]} g</td><td>{m["tluszcz"]} g</td><td>{m["kcal"]} kcal</td></tr></tbody>
  </table>
</div>
{folio(n)}''')


def page_end(n):
    return page("end", f'''{running()}
<p class="note">na koniec</p>
<h2>Smacznego!</h2>
<p>Mamy nadzieję, że choć jeden z tych deserów trafi na Wasz niedzielny stół. Jeśli coś wyjdzie wyjątkowo dobrze (albo wyjątkowo źle), napisz do nas na <b>kontakt@ketoboomers.pl</b>. Chętnie zobaczymy zdjęcie Twojego wypieku.</p>
<div class="box">
  <h3>Co dalej?</h3>
  <ul class="ticks">
    <li>Na <b>ketoboomers.pl</b> odbierzesz darmowy zestaw 5 przepisów na keto chleb i bułki oraz przeczytasz poradniki na blogu.</li>
    <li>Pierwszy ebook, <b>Keto pieczywo</b>, jest w przygotowaniu. Osoby z listy mailingowej dowiedzą się o premierze pierwsze.</li>
  </ul>
</div>
<p class="fine">Przepisy mają charakter informacyjny i nie zastępują porady lekarza ani dietetyka. Wartości odżywcze są orientacyjne. Przy cukrzycy, insulinooporności i innych chorobach przewlekłych zmianę diety skonsultuj ze specjalistą. Uważaj na alergeny wymienione przy każdym przepisie.</p>
{folio(n)}''')


def page_back():
    return page("back", f'''<div class="back-inner">
  {LOGO}
  <p class="back-name">KetoBoomers</p>
  <p class="back-sub">Rodzinna piekarnia keto</p>
  <p class="back-tag">Wypieki bez cukru, bez smaku kompromisu.</p>
  <p class="back-url">ketoboomers.pl</p>
</div>
<div class="gingham back-ribbon" aria-hidden="true"></div>''')


def build_html():
    pages = [page_cover(), page_intro(2), page_toc(3), page_pantry(4)]
    for i, r in enumerate(PRZEPISY):
        a = strona_przepisu(i)
        pages.append(page_recipe_a(i, r, a))
        pages.append(page_recipe_b(i, r, a + 1))
    pages.append(page_end(strona_przepisu(len(PRZEPISY))))
    pages.append(page_back())
    body = "".join(pages)
    doc = f'''<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<title>{TITLE} | KetoBoomers.pl</title>
<link rel="stylesheet" href="ebook.css">
</head>
<body>
{body}</body>
</html>
'''
    return nbsp(doc)


def find_chrome():
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    for pattern in ("/opt/pw-browsers/chromium-*/chrome-linux*/chrome",
                    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        found = sorted(glob.glob(pattern))
        if found:
            return found[-1]
    return None


def render_pdf(html_path, pdf_path):
    chrome = find_chrome()
    if not chrome:
        sys.exit("Nie znaleziono Chrome/Chromium. Ustaw zmienną CHROME na ścieżkę do przeglądarki.")
    cmd = [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--allow-file-access-from-files",
           "--no-pdf-header-footer", "--virtual-time-budget=15000",
           f"--print-to-pdf={pdf_path}", f"file://{html_path}"]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)


def main():
    out = HERE / "index.html"
    out.write_text(build_html(), encoding="utf-8")
    print(f"zapisano {out.name} ({len(PRZEPISY)} przepisów, {4 + 2 * len(PRZEPISY) + 2} stron)")
    for i, r in enumerate(PRZEPISY):
        m = makra(r)
        print(f'  {i + 1:2d}. {r["tytul"]:42s} {m["kcal"]:4d} kcal  B {m["bialko"]:3d}  T {m["tluszcz"]:3d}  W {m["wegle"]}'
              f'   wariant: {rozmiar_b(r).strip() or 'normal':7s}{rozmiar_a(r)}')
    if "--pdf" in sys.argv:
        pdf = HERE / PDF_NAME
        render_pdf(str(out), str(pdf))
        print(f"zapisano {pdf.name} ({pdf.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
