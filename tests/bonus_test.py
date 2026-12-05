"""Admin ek puanı: oylardan çıkan sonucun ÜSTÜNE eklenir (100 üzerinden), sıralamayı
değiştirir, eksi kabul edilmez, 100'ü geçebilir, "Oylamayı Sıfırla" silmez, ayrı
sıfırlama siler, Excel'de ayrı sütun/sayfa olarak görünür.
Çalıştır: python tests/bonus_test.py  (repo kökünden)"""
import os, sys, tempfile

# Gerçek kullanıcı verisine (%LOCALAPPDATA%\JamDeck) ASLA dokunma:
# backend import edilmeden önce veri klasörünü geçici dizine yönlendir.
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="jamdeck_test_")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend import voting_server as vsm  # noqa: E402
from backend.voting_server import VotingServer  # noqa: E402

P = F = 0
def chk(name, ok, extra=""):
    global P, F
    if ok: P += 1; print(f"PASS  {name}" + (f" — {extra}" if extra else ""))
    else:  F += 1; print(f"FAIL  {name}" + (f" — {extra}" if extra else ""))

srv = VotingServer()
srv.config = {
    "scale": 10,
    "categories": [{"id": "overall", "label": "Genel", "weight": 100, "enabled": True}],
    "groups": {"jury": {"enabled": True, "weight": 100, "label": "Jüri"}},
}
srv.votes = [
    {"group": "jury", "game_id": "A", "game_name": "Alpha", "voter": "j1", "scores": {"overall": 8}, "ts": 1},
    {"group": "jury", "game_id": "B", "game_name": "Beta",  "voter": "j1", "scores": {"overall": 6}, "ts": 2},
]

def res():
    return {g["id"]: g for g in srv.get_results()["games"]}, [g["id"] for g in srv.get_results()["games"]]

g, order = res()
chk("ek puansız: Alpha önde", order == ["A", "B"], str(order))
chk("ek puansız: bonus=0, sonuç=oy puanı", g["B"]["bonus"] == 0 and g["B"]["weighted"] == g["B"]["vote_weighted"] == 6)

chk("eksi puan reddedilir", vsm.set_bonus("B", -5).get("error") == "bad_points")
chk("geçersiz puan reddedilir", vsm.set_bonus("B", "abc").get("error") == "bad_points")
chk("oyunsuz kayıt reddedilir", vsm.set_bonus("", 5).get("error") == "no_game")

r = vsm.set_bonus("B", 25, "Tema kullanımı", "Beta")
chk("Beta'ya +25 (100 üzerinden)", r.get("ok") is True, str(r))
g, order = res()
chk("Beta sonucu = 60 + 25 = 85/100", abs(g["B"]["weighted"] - 8.5) < 1e-9, str(g["B"]["weighted"]))
chk("Beta oy puanı değişmedi (60/100)", g["B"]["vote_weighted"] == 6)
chk("ek puanla sıralama değişti: Beta önde", order == ["B", "A"], str(order))

vsm.set_bonus("A", 50)
g, _ = res()
chk("100'ü geçebilir: 80 + 50 = 130/100", abs(g["A"]["weighted"] - 13.0) < 1e-9, str(g["A"]["weighted"]))

vsm.set_bonus("Z", 10, "", "Zeta")
g, order = res()
chk("oy almamış ama ek puanlı oyun listede", "Z" in g and g["Z"]["name"] == "Zeta" and g["Z"]["total_votes"] == 0, str(order))

vsm.set_bonus("Z", 0)
chk("0 puan + boş not = kayıt silinir", "Z" not in vsm.load_bonus())

# Excel
tmp = os.path.join(tempfile.gettempdir(), "jamdeck_bonus_test.xlsx")
srv.export_xlsx(tmp)
from openpyxl import load_workbook
wb = load_workbook(tmp)
ws = wb["Özet"]
hdr = [c.value for c in ws[1]]
rows = {r[1]: r for r in ws.iter_rows(min_row=2, values_only=True)}
chk("Excel Özet: Sonuç / Oy Puanı / Ek Puan sütunları", hdr[2:5] == ["Sonuç Puanı (/100)", "Oy Puanı (/100)", "Ek Puan"], str(hdr))
chk("Excel Beta: 85 = 60 + 25", rows["Beta"][2:5] == (85, 60, 25), str(rows["Beta"][2:5]))
eks = list(wb["Ek Puanlar"].iter_rows(min_row=2, values_only=True))
chk("Excel Ek Puanlar sayfası: miktar + not", ("Beta", 25, "Tema kullanımı") in eks, str(eks))

# Oylamayı sıfırla ek puanı SİLMEZ; ayrı düğme siler
srv.reset_votes()
chk("Oylamayı Sıfırla ek puanları korur", vsm.load_bonus().get("B", {}).get("points") == 25)
vsm.reset_bonus()
chk("Ek puanları sıfırla hepsini siler", vsm.load_bonus() == {})

print(f"\n{P}/{P+F} passed")
sys.exit(1 if F else 0)
