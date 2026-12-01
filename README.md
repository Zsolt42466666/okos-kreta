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

## Telepítés
**Marketplace (HA 2026.11-től, korábban HACS):** egyéni tárolóként add hozzá a repo címét, típus: Integráció → Letöltés → HA újraindítás.
**Kézzel:** a `custom_components/okos_kreta` mappát másold a HA `/config/custom_components/` mappájába, majd HA újraindítás.

Utána: Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → **Okos Kréta**.
Kell: iskola neve, a gyerek **oktatási azonosítója** és **Kréta jelszava**. Minden gyereket külön adj hozzá.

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
Kell hozzá: [button-card](https://github.com/custom-cards/button-card) és egy `input_boolean.kreta_napkozi_elrejtese` kapcsoló segéd.
A beállítás lépései a fájl elején vannak.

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
