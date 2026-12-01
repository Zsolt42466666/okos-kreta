# Okos Kréta – e-Kréta Home Assistanthoz

> **Nem hivatalos** integráció. Nincs kapcsolatban a Kréta fejlesztőivel/üzemeltetőivel.
> Úgy lép be, mint a Kréta mobilapp; ha a Kréta változtat, javítás kellhet.

## Mit tud (gyerekenként)

**Push értesítés** (mellékelt blueprinttel) – csak a valóban újra, újraindítás után sem spamel:
új jegy · beírás/dicséret · hiányzás/késés · bejelentett dolgozat · új házi · elmaradt óra · helyettesítés · Kréta üzenet

**Szenzorok**
| Entitás | Mit mutat |
|---|---|
| `sensor.<gyerek>_kovetkezo_ora` | most tartó / következő óra (percre vált), terem, tanár, dolgozat |
| `sensor.<gyerek>_mai_elso_ora`, `_holnapi_elso_ora` | időpont – ébresztő, fűtés, indulás automatizáláshoz |
| `sensor.<gyerek>_mai_utolso_ora_vege`, `_holnapi_utolso_ora_vege` | mikor kell érte menni |
| `sensor.<gyerek>_mai_orak`, `_holnapi_orak` | órák száma + teljes lista (elmaradt, helyettesítés jelölve) |
| `sensor.<gyerek>_atlag` | **súlyozott** átlag, tantárgyanként, + hány ötös kell a 4,5-höz |
| `sensor.<gyerek>_uj_jegyek` | tényleg új jegyek száma (gombbal nyugtázható) |
| `sensor.<gyerek>_utolso_jegy` | érték, tantárgy, súly, téma, tanár |
| `sensor.<gyerek>_kozelgo_dolgozatok`, `_kozelgo_hazik` | csak a jövőbeli / meg nem oldott |
| `sensor.<gyerek>_igazolatlan_orak` | + igazolandó, késések percben |
| `sensor.<gyerek>_utolso_feljegyzes`, `_utolso_uzenet`, `_kovetkezo_szunet` | |

**Bináris szenzorok:** ma/holnap tanítási nap (az elmaradt órák nem számítanak), ma/holnap dolgozat, ma/holnap órarend-változás

**Naptárak:** órarend (❌ elmarad, 🔄 helyettesítés, ⚠️ dolgozat), dolgozatok, házik, tanév rendje

**Action:** `okos_kreta.nap_lekerdezese` – egy nap minden adata gyerekenként (hangasszisztenshez: „mi lesz holnap Bencének?”), `okos_kreta.frissites`

## Ami jobb a meglévő megoldásoknál
- Minden gyereknek **saját süti-tár**, a jelszavas belépések sorban futnak → több gyereknél nem keveredhet a fiók.
- Minden belépés **friss, véletlen PKCE-vel** (nem bemásolt fix kulcsokkal).
- Elmaradt óra és helyettesítés kezelve; a „tanítási nap” ezt figyelembe veszi.
- Ha a Kréta leáll, az utolsó adat marad kint, nem lesz minden „nem elérhető”.
- Éjjel (22–05) nem zaklatja a Krétát, a ma/holnap állapotok attól még éjfélkor átfordulnak.
- Iskolakereső név/város alapján, ékezet nélkül is („szeged arany”).
- Érzékeny adatot (anyja neve, születési adatok, telefon, e-mail) **nem tárol**.
- Teljesen magyar felület, kiszámítható entitás ID-k.

## Telepítés lépésről lépésre

### 1. Az integráció letöltése
**A) Marketplace-ből (HA 2026.11 vagy újabb – ez váltotta a HACS-ot)**
1. **Beállítások → Marketplace**
2. Jobb felül: **Add from link** (Hozzáadás link alapján)
3. A **GitHub link** mezőbe: `https://github.com/Zsolt42466666/okos-kreta` → **Add**
4. Megnyílik az Okos Kréta oldala → **Download** (Letöltés)
5. HA újraindítás: **Beállítások → Rendszer → Javítások** alatt megjelenik egy újraindítás-kérés, azt nyomd meg.

Egyéni tároló hozzáadásához a Marketplace kérheti, hogy kösd össze a GitHub-fiókodat.

**B) Régebbi HA, HACS-szal:** HACS → jobb felül ⋮ → **Egyéni tárolók** → a fenti link, típus: **Integráció** → Hozzáadás → keresd meg: Okos Kréta → Letöltés → HA újraindítás.

**C) Kézzel:** töltsd le a tárolót (zöld **Code** gomb → **Download ZIP**), és a benne lévő `custom_components/okos_kreta` mappát
másold a HA `/config/custom_components/` mappájába (pl. Studio Code Server vagy File editor apppal). Utána HA újraindítás.

### 2. Gyerek hozzáadása
1. **Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása** → keresd: **Okos Kréta**
2. Írd be az iskola nevét vagy városát (ékezet nélkül is jó), válaszd ki a listából.
   Ha nem jön lista, a kódot kézzel kell megadni (lásd lent: *Iskolakód kézzel*).
3. Belépés a **gyerek tanulói adataival**: felhasználónév = oktatási azonosító (11 jegyű szám), jelszó = a gyerek Kréta-jelszava.
   A szülői (`G01` végű) belépés nem működik.
4. Minden gyereket külön adj hozzá (újra: Integráció hozzáadása → Okos Kréta).

Az entitások neve a gyerek nevéből lesz, pl. `sensor.nagy_anna_atlag`. Ezt az előtagot (`nagy_anna`) a dashboardnál kell majd beírni.

### Iskolakód kézzel
Ha az iskolakereső nem ad listát, a kódot kézzel kell beírni. Ez az iskola Kréta-címének eleje
(`<kód>.e-kreta.hu`):
- **tankerületi iskolák:** `klik` + számok, pl. `klik012345001`
- **szakképzési centrumok (SZC) iskolái:** betűs kód kötőjellel, pl. `bkszc-szamos`

## Ismert korlátok
- **Csak tanulói belépés.** A szülői (gondviselői, `G01` végű) fiók nem működik, a gyerek saját belépése kell.
  Alapból: felhasználónév = oktatási azonosító, jelszó = születési dátum (`ÉÉÉÉ-HH-NN`), ha még nem változtatták meg.
- **Házi feladat készre jelölése** (pipa a Krétába) még nincs.
- **Kréta üzenetek:** külön szerveren vannak, nem minden fióknál jönnek le.
- A Kréta lekérdezésenként max. 3 hetet (házik, mulasztások) vagy 1 hónapot (jegyek, órarend, dolgozatok) enged;
  az integráció ezt magától darabolja.

## Értesítés
Másold a `blueprints/automation/okos_kreta/kreta_ertesites.yaml` fájlt a `/config/blueprints/automation/okos_kreta/` mappába,
majd Beállítások → Automatizálások → Tervrajzok → **Okos Kréta – értesítés telefonra**.

Saját automatizáláshoz az esemény: `okos_kreta_esemeny` – mezők: `diak`, `tipus`, `cim`, `uzenet`, `adat`.

## Dashboard
**Teljes, sötét, 3D-s dashboard:** `examples/okos_kreta_dashboard.yaml`
fejléc (következő óra, átlag, dolgozat, igazolatlan, szünetig) · mai/holnapi órarend (dolgozat, helyettesítés, elmaradt óra jelölve) ·
házi feladatok határidő-címkékkel („Mára”, „Következő tanítási napra”) · számonkérések · utolsó jegy és feljegyzés ·
tantárgyi átlagok („hány ötös kell még”) · mulasztások · napközi elrejtése kapcsoló.

Beállítás:
1. **button-card telepítése:** Beállítások → Marketplace → keresd: **button-card** → Download → frissítsd a böngészőt (F5).
2. **Napközi kapcsoló:** Beállítások → Eszközök és szolgáltatások → **Segédek** → Segéd létrehozása → **Kapcsoló**,
   név: `Kréta napközi elrejtése` (így az entitás `input_boolean.kreta_napkozi_elrejtese` lesz).
3. **Új dashboard:** Beállítások → Irányítópultok → Irányítópult hozzáadása → Új irányítópult a semmiből, név pl. `Kréta`.
4. Nyisd meg → jobb felül ceruza (Szerkesztés) → ⋮ → **Nyers konfigurációszerkesztő** → töröld ki, ami benne van,
   és másold be az [`examples/okos_kreta_dashboard.yaml`](examples/okos_kreta_dashboard.yaml) teljes tartalmát.
5. Még a szerkesztőben **Ctrl+H** (csere): `kovacs_bence` → a gyereked előtagja (pl. `nagy_anna`) → Az összes cseréje.
6. Keresd meg a `nev: Bence` és `iskola: Iskola neve` sorokat (minden kártyánál ott vannak), írd át. Mentés.
7. Kép (nem kötelező): tegyél egy képet a `/config/www/` mappába (pl. `anna.jpg`), és a `kep:` sorokba írd: `/local/anna.jpg`.

Több gyereknél a nézetet (`views` alatti részt) másold le még egyszer, a másik gyerek előtagjával.

**Egyszerű kártya:** `examples/dashboard_kartya.yaml` (beépített kártyákból, külön kártya nem kell).

## Változások
**1.1.0**
- SZC-s (nem `klik` kezdetű) iskolakódok elfogadása kézi megadásnál
- A Kréta dátumkorlátai szerinti darabolt lekérdezés (házik, mulasztások: 3 hét; jegyek, órarend, dolgozatok: 1 hónap)
- A `TovabbiAdatok` 403-as hibája nem állítja le az integrációt
- Naptárak javítása újabb HA-verziókhoz (`CalendarEntityDescription`)
- Az utolsó jegy állapotában a tantárgy is látszik, a feljegyzésnél a teljes szöveg

**1.0.0** – első változat

## Fejlesztés
```
pip install pytest-homeassistant-custom-component aioresponses
pytest
```
