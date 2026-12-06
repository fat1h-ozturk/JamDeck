"""Tema Uyumu "son çarpan": ağırlıklı ortalamaya girmez; oylardan çıkan puan
tema ortalaması/scale ile çarpılır (×0.1–×1.0); ek puan çarpandan SONRA eklenir.
Çalıştır: python tests/multiplier_test.py  (repo kökünden)"""
import os, sys, tempfile

# Gerçek kullanıcı verisine (%LOCALAPPDATA%\JamDeck) ASLA dokunma:
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="jamdeck_test_")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend import voting_server as vsm  # noqa: E402
from backend.voting_server import VotingServer  # noqa: E402

P = F = 0
def chk(name, ok, extra=""):
    global P, F
    if ok: P += 1; print(f"PASS  {name}" + (f" — {extra}" if extra else ""))
    else:  F += 1; print(f"FAIL  {name}" + (f" — {extra}" if extra else ""))

def close(a, b): return a is not None and abs(a - b) < 1e-6

def make(mult=True):
    s = VotingServer()
    s.config = {
        "scale": 10,
        "categories": [
            {"id": "overall", "label": "Genel", "weight": 50, "enabled": True},
            {"id": "fun", "label": "Eğlence", "weight": 50, "enabled": True},
            {"id": "theme", "label": "Tema Uyumu", "weight": 15, "enabled": True, **({"multiplier": True} if mult else {})},
        ],
        "groups": {"jury": {"enabled": True, "weight": 60, "label": "Jüri"},
                   "audience": {"enabled": True, "weight": 40, "label": "Seyirci"}},
    }
    s.votes = [
        # A: genel/eğlence 8 → temel 8.0; tema 6 → ×0.6 → 4.8 (48/100)
        {"group": "jury", "game_id": "A", "game_name": "Alpha", "voter": "j1", "scores": {"overall": 8, "fun": 8, "theme": 6}, "ts": 1},
        # B: temel 6.0; tema 10 → ×1.0 → 6.0 (60/100) → tema sayesinde A'yı geçer
        {"group": "jury", "game_id": "B", "game_name": "Beta", "voter": "j1", "scores": {"overall": 6, "fun": 6, "theme": 10}, "ts": 2},
        # C: tema oyu yok → ceza yok (×1)
        {"group": "jury", "game_id": "C", "game_name": "Gamma", "voter": "j1", "scores": {"overall": 5, "fun": 5}, "ts": 3},
        # D: iki grup, farklı tema: jüri 4, seyirci 9 → grup ağırlıklı 0.6*4+0.4*9 = 6.0 → ×0.6
        {"group": "jury", "game_id": "D", "game_name": "Delta", "voter": "j1", "scores": {"overall": 10, "fun": 10, "theme": 4}, "ts": 4},
        {"group": "audience", "game_id": "D", "game_name": "Delta", "voter": "a1", "scores": {"overall": 10, "fun": 10, "theme": 9}, "ts": 5},
    ]
    return s

s = make()
res = s.get_results(); g = {x["id"]: x for x in res["games"]}
chk("çarpan kategorisi bildiriliyor", res.get("multiplier_category") == "theme")
chk("A: temel puan temayı içermez (8.0)", close(g["A"]["base_weighted"], 8.0), str(g["A"]["base_weighted"]))
chk("A: tema 6 → ×0.6", close(g["A"]["multiplier"], 0.6), str(g["A"]["multiplier"]))
chk("A: sonuç 8.0 × 0.6 = 4.8 (48/100)", close(g["A"]["weighted"], 4.8), str(g["A"]["weighted"]))
chk("B: tema 10 → ×1.0, sonuç 6.0", close(g["B"]["multiplier"], 1.0) and close(g["B"]["weighted"], 6.0))
chk("sıralama: tema sayesinde B, A'nın önünde", [x["id"] for x in res["games"]].index("B") < [x["id"] for x in res["games"]].index("A"))
chk("C: tema oyu yok → ceza yok (×1), sonuç 5.0", g["C"]["multiplier"] is None and close(g["C"]["weighted"], 5.0))
chk("D: grup ağırlıklı tema 6.0 → ×0.6, 10 × 0.6 = 6.0", close(g["D"]["multiplier"], 0.6) and close(g["D"]["weighted"], 6.0), f"{g['D']['multiplier']} {g['D']['weighted']}")
chk("grup skorları da temayı içermez (Jüri A = 8.0)", close(g["A"]["groups"]["jury"]["score"], 8.0))

vsm.set_bonus("A", 10)
g = {x["id"]: x for x in s.get_results()["games"]}
chk("ek puan çarpandan SONRA: 48 + 10 = 58/100", close(g["A"]["weighted"], 5.8), str(g["A"]["weighted"]))
chk("oy puanı (çarpan sonrası) 48/100", close(g["A"]["vote_weighted"], 4.8))

tmp = os.path.join(tempfile.gettempdir(), "jamdeck_mult_test.xlsx")
s.export_xlsx(tmp)
from openpyxl import load_workbook
wb = load_workbook(tmp); ws = wb["Özet"]
hdr = [c.value for c in ws[1]]
rows = {r[1]: r for r in ws.iter_rows(min_row=2, values_only=True)}
chk("Excel: çarpan sütunları", hdr[6:8] == ["Çarpan Öncesi (/100)", "Tema Uyumu Çarpanı"], str(hdr))
chk("Excel Alpha: 58 = 48 + 10, çarpan öncesi 80, ×0.6", rows["Alpha"][2:5] == (58, 48, 10) and rows["Alpha"][6:8] == (80, 0.6), str(rows["Alpha"]))
chk("Excel Gamma: tema oyu yok yazıyor", rows["Gamma"][7] == "oy yok (×1)", str(rows["Gamma"][7]))
kh = [c.value for c in wb["Kategori Kırılımı"][1]]
chk("Excel Kategori Kırılımı: tema 'son çarpan' olarak işaretli", "Tema Uyumu (son çarpan)" in kh, str(kh))
met = [r for r in wb["Metodoloji"].iter_rows(values_only=True) if r[0] == "Hesaplama Yöntemi"]
chk("Excel Metodoloji çarpanı açıklıyor", met and "Tema Uyumu çarpanı" in met[0][1], str(met))
vsm.reset_bonus()

# çarpan kapalıyken tema normal ağırlıklı kategori
s2 = make(mult=False)
res2 = s2.get_results(); g2 = {x["id"]: x for x in res2["games"]}
chk("çarpan kapalı: multiplier_category yok", res2.get("multiplier_category") is None)
exp = (8 * 50 + 8 * 50 + 6 * 15) / 115
chk("çarpan kapalı: tema ağırlıklı ortalamaya girer", close(g2["A"]["weighted"], round(exp, 2)) or abs(g2["A"]["weighted"] - exp) < 0.01, f"{g2['A']['weighted']} vs {exp:.4f}")
wb2_path = os.path.join(tempfile.gettempdir(), "jamdeck_mult_test2.xlsx"); s2.export_xlsx(wb2_path)
hdr2 = [c.value for c in load_workbook(wb2_path)["Özet"][1]]
chk("çarpan kapalı: Excel'de çarpan sütunu yok", "Çarpan Öncesi (/100)" not in hdr2, str(hdr2))

print(f"\n{P}/{P+F} passed")
sys.exit(1 if F else 0)
