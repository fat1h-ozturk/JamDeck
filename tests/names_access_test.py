"""Seyirci "İsim" girişi: listedeki ad soyad ile giriş, her isim tek telefona,
serbest bırakma, Excel'de isim. Gerçek VotingServer'ı HTTP üzerinden sürer.
Çalıştır: python tests/names_access_test.py  (repo kökünden)"""
import sys, os, json, tempfile, urllib.request, urllib.error

# Gerçek kullanıcı verisine (%LOCALAPPDATA%\JamDeck) ASLA dokunma:
# backend import edilmeden önce veri klasörünü geçici dizine yönlendir.
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="jamdeck_test_")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.voting_server import VotingServer, norm_name  # noqa: E402

P = F = 0
def chk(name, ok, extra=""):
    global P, F
    if ok: P += 1; print(f"PASS  {name}" + (f" — {extra}" if extra else ""))
    else:  F += 1; print(f"FAIL  {name}" + (f" — {extra}" if extra else ""))

chk("norm: büyük harf + Türkçe harf + boşluk", norm_name("  AHMET  Yılmaz") == norm_name("ahmet yilmaz"))
chk("norm: İ/ı/ş/ç/ö/- toleransı", norm_name("İrem Işık") == "irem isik" and norm_name("Şule Çağlar-Öz") == "sule caglar oz")

config = {
    "scale": 10,
    "categories": [{"id": "overall", "label": "Genel", "weight": 30, "enabled": True}],
    "groups": {
        "audience": {"enabled": True, "weight": 25, "label": "Seyirci", "access": "names",
                     # aynı isim iki kez: iki ayrı kişi (ör. iki "Ahmet Yılmaz")
                     "names": ["Ahmet Yılmaz", "Şule Öz", "Ahmet Yılmaz", "  "]},
    },
    "rateLimit": {"enabled": False},
}
vs = VotingServer()
r = vs.start(port=8807, config=config)
base = f"http://127.0.0.1:{r['port']}"
tok = [t for t, g in vs.tokens.items() if g == "audience"][0]
vs.set_current({"id": "g1", "name": "Oyun A"})


def call(path, body=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def claim(voter, name):
    return call("/api/access", {"t": tok, "voter": voter, "name": name})[1]


def vote(voter, score=7):
    return call("/api/vote", {"t": tok, "game_id": "g1", "scores": {"overall": score}, "voter": voter})


try:
    cur = call(f"/api/current?t={tok}&voter=A")[1]
    chk("giriş öncesi: access=names, authed değil", cur.get("access") == "names" and cur.get("authed") is False, str(cur.get("access")))
    s, d = vote("A")
    chk("girişsiz oy RED", s == 403 and d.get("error") == "need_access", f"{s} {d}")

    chk("listede olmayan isim RED", claim("X", "Mehmet Kaya").get("error") == "bad_name")
    chk("boş isim RED", claim("X", "   ").get("error") == "bad_name")
    chk("A: farklı yazımla giriş OK", claim("A", "ahmet  YILMAZ").get("ok") is True)
    chk("A: tekrar giriş (aynı telefon) OK", claim("A", "Ahmet Yılmaz").get("ok") is True)
    chk("B: aynı isim 2. kopya → OK", claim("B", "Ahmet Yilmaz").get("ok") is True)
    chk("C: aynı isim 3. kez → name_used", claim("C", "Ahmet Yılmaz").get("error") == "name_used")
    chk("D: Şule Öz OK", claim("D", "sule oz").get("ok") is True)

    cur = call(f"/api/current?t={tok}&voter=A")[1]
    chk("A artık authed", cur.get("authed") is True)
    s, d = vote("A", 9)
    chk("A oyu kabul", s == 200 and d.get("ok") is True, f"{s} {d}")
    s, d = vote("C")
    chk("C (girişsiz) oyu RED", s == 403, f"{s} {d}")

    ac = vs.get_access_codes()["audience"]
    chk("admin: 3/3 koltuk dolu", ac["used"] == 3 and ac["seats"] == 3, f"{ac['used']}/{ac['seats']}")
    chk("admin: boş satır sayılmadı", [n["name"] for n in ac["names"]] == ["Ahmet Yılmaz", "Şule Öz", "Ahmet Yılmaz"])

    tmp = os.path.join(tempfile.gettempdir(), "jamdeck_names_test.xlsx")
    vs.export_xlsx(tmp)
    from openpyxl import load_workbook
    wb = load_workbook(tmp)
    raw_voters = [row[2] for row in wb["Ham Oylar"].iter_rows(min_row=2, values_only=True)]
    chk("Excel Ham Oylar: voterId yerine isim", raw_voters == ["Ahmet Yılmaz"], str(raw_voters))
    aud = [row[1] for row in wb["Denetim"].iter_rows(min_row=2, values_only=True)]
    chk("Excel Denetim: isim", aud == ["Ahmet Yılmaz"], str(aud))

    # yanlış kişi aldıysa organizatör serbest bırakır → o telefonun oyları silinir
    rel = vs.release_name("audience", "AHMET YILMAZ")
    chk("serbest bırak: 2 telefon (A,B)", rel.get("released") == 2, str(rel))
    chk("serbest bırakınca A'nın oyu silindi", not any(v["voter"] == "A" for v in vs.votes))
    cur = call(f"/api/current?t={tok}&voter=A")[1]
    chk("A yetkisi kalktı", cur.get("authed") is False)
    chk("C artık girebiliyor", claim("C", "Ahmet Yılmaz").get("ok") is True)
    chk("Şule (D) etkilenmedi", vs.voter_name("audience", "D") == "Şule Öz")

    # oylama sırasında isim ekleme (set_config)
    cfg2 = json.loads(json.dumps(config)); cfg2["groups"]["audience"]["names"].append("Geç Gelen")
    vs.set_config(cfg2)
    chk("sonradan eklenen isim girebiliyor", claim("E", "gec gelen").get("ok") is True)

    # prova sonrası: tümünü serbest bırak → oylar kalır, isimler yeniden alınabilir
    vs2 = VotingServer(); vs2.config = cfg2; vs2._load_access()
    chk("yeniden açılışta isim bağları korunur", vs2.voter_name("audience", "C") == "Ahmet Yılmaz" and vs2.voter_name("audience", "E") == "Geç Gelen")
    n_votes = len(vs.votes)
    vote("C", 5)
    ra = vs.release_all_names("audience")
    chk("tümünü serbest bırak", ra.get("ok") and ra.get("released") == 3, str(ra))
    chk("tümünü serbest bırakınca oylar kalır", len(vs.votes) == n_votes + 1)
    chk("tümünü serbest bırakınca yetki kalkar", call(f"/api/current?t={tok}&voter=C")[1].get("authed") is False)
    chk("isim yeniden alınabilir", claim("Z", "Şule Öz").get("ok") is True)
finally:
    vs.stop()

print(f"\n{P}/{P+F} passed")
sys.exit(1 if F else 0)
