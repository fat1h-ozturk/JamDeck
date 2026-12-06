"""PUANLAMA DOĞRULAMA — JamDeck'in kendi kodundan BAĞIMSIZ kontroller.

1) Elle (kesirlerle) hesaplanmış örnek: beklenen değerler SABİT sayı olarak yazılı.
2) Bağımsız referans hesaplayıcı (Fraction, kesin aritmetik) ile 400 rastgele jam karşılaştırması.
3) Mantık kuralları: monotonluk, bağımsızlık, ölçek değişmezliği, sıra değişmezliği, yeniden oy.
4) Uçtan uca: oylar gerçek HTTP sunucusuna gönderilir; Excel'deki sonuçlar referansla karşılaştırılır.

Çalıştır: python tests/scoring_verification_test.py   (repo kökünden)
"""
import os, sys, json, random, tempfile, urllib.request, urllib.error
from fractions import Fraction as Fr

# Gerçek kullanıcı verisine (%LOCALAPPDATA%\\JamDeck) ASLA dokunma:
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="jamdeck_verify_")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend import voting_server as vsm  # noqa: E402
from backend.voting_server import VotingServer  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

P = F = 0
def chk(name, ok, extra=""):
    global P, F
    if ok: P += 1; print(f"PASS  {name}" + (f" — {extra}" if extra else ""))
    else:  F += 1; print(f"FAIL  {name}" + (f" — {extra}" if extra else ""))

EPS = 1e-9


# ───────────────────────── bağımsız referans hesaplayıcı ─────────────────────────
def reference(config, votes, bonus=None):
    """Kuralların yazılı tanımı, JamDeck kodundan bağımsız, kesin kesirlerle:
    - Bir (grup, oyun, seçmen) için yalnız SON oy geçerlidir.
    - Kategori ortalaması = o gruptaki o oyuna verilen puanların ortalaması.
    - Grup puanı = etkin ve oy almış, ÇARPAN OLMAYAN kategorilerin ağırlıklı ortalaması.
    - Oy puanı = etkin ve puanı olan grupların ağırlıklı ortalaması (oy almayan grup hesaba girmez).
    - Çarpan (varsa) = çarpan kategorisinin grup ağırlıklı ortalaması / ölçek; oy yoksa 1.
    - Sonuç = oy puanı × çarpan + ek puan × ölçek/100.   (ölçek = 10)
    Döner: {oyun_id: sonuç (1–ölçek biriminde, Fraction)}"""
    scale = config["scale"]
    cats = [c for c in config["categories"] if c.get("enabled", True)]
    mult = next((c["id"] for c in cats if c.get("multiplier")), None)
    sumc = [c for c in cats if c["id"] != mult]
    groups = {n: g for n, g in config["groups"].items() if g.get("enabled", True)}
    last = {}
    for v in votes:                                   # son oy geçerli
        last[(v["group"], v["game_id"], v["voter"])] = v
    data = {}                                         # oyun -> grup -> kategori -> [puan]
    for (grp, gid, _), v in last.items():
        for cid, sc in v["scores"].items():
            data.setdefault(gid, {}).setdefault(grp, {}).setdefault(cid, []).append(Fr(sc))
    out = {}
    for gid, by_grp in data.items():
        gscore, gavg = {}, {}
        for n in groups:
            cv = by_grp.get(n, {})
            avg = {cid: sum(l) / len(l) for cid, l in cv.items() if l}
            gavg[n] = avg
            num = sum(avg[c["id"]] * c["weight"] for c in sumc if c["id"] in avg)
            den = sum(c["weight"] for c in sumc if c["id"] in avg)
            if den:
                gscore[n] = num / den
        den = sum(groups[n]["weight"] for n in gscore)
        vote = sum(gscore[n] * groups[n]["weight"] for n in gscore) / den if den else Fr(0)
        m = Fr(1)
        if mult:
            parts = [(groups[n]["weight"], gavg[n][mult]) for n in groups if mult in gavg.get(n, {})]
            wsum = sum(w for w, _ in parts)
            if wsum:
                m = sum(w * a for w, a in parts) / wsum / scale
        out[gid] = vote * m
    for gid, b in (bonus or {}).items():
        out[gid] = out.get(gid, Fr(0)) + Fr(str(b)) * scale / 100
    return out


def jd(config, votes):
    s = VotingServer(); s.config = config; s.votes = list(votes); s._rebuild_index()
    return s


def cfg_std(mult=True, gw=(60, 25, 15)):
    return {"scale": 10,
            "categories": [
                {"id": "overall", "label": "Genel", "weight": 30, "enabled": True},
                {"id": "fun", "label": "Eğlence", "weight": 25, "enabled": True},
                {"id": "theme", "label": "Tema Uyumu", "weight": 15, "enabled": True, **({"multiplier": True} if mult else {})},
                {"id": "originality", "label": "Özgünlük", "weight": 12, "enabled": True},
                {"id": "art", "label": "Görsel/Sanat", "weight": 10, "enabled": True},
                {"id": "audio", "label": "Ses/Müzik", "weight": 8, "enabled": True}],
            "groups": {"jury": {"enabled": True, "weight": gw[0], "label": "Jüri"},
                       "audience": {"enabled": True, "weight": gw[1], "label": "Seyirci"},
                       "team": {"enabled": True, "weight": gw[2], "label": "Ekip"}}}


def V(grp, gid, voter, **sc):
    return {"group": grp, "game_id": gid, "game_name": gid, "voter": voter, "scores": sc, "ts": 0}


# ───────────────────────── 1) elle hesaplanmış örnek ─────────────────────────
print("— 1) Elle hesaplanmış örnek —")
hand_votes = [
    V("jury", "X", "j1", overall=8, fun=6, originality=7, art=9, audio=5, theme=8),
    V("jury", "X", "j2", overall=6, fun=8, originality=9, art=7, audio=7, theme=6),
    V("audience", "X", "a1", overall=10, fun=10, originality=10, art=10, audio=10, theme=10),
]
# Elle:
#  Jüri kategori ort.: genel 7, eğlence 7, özgünlük 8, sanat 8, ses 6, tema 7
#  Jüri puanı = (7·30 + 7·25 + 8·12 + 8·10 + 6·8) / 85 = 609/85 = 7.16470588…
#  Seyirci puanı = 10;  Ekip oy vermedi → hesaba girmez
#  Oy puanı (çarpan öncesi) = (609/85·60 + 10·25) / 85 = 11558/1445 = 7.99861591…  → 79.98616/100
#  Tema ort. = (7·60 + 10·25) / 85 = 134/17 = 7.88235294…  → çarpan ×0.78823529…
#  Sonuç = 11558/1445 × 134/170 = 774386/122825 = 6.30479136…  → 63.04791/100
s = jd(cfg_std(), hand_votes)
x = {g["id"]: g for g in s.get_results()["games"]}["X"]
chk("Jüri puanı = 609/85", abs(x["groups"]["jury"]["score"] - 609 / 85) < EPS, x["groups"]["jury"]["score"])
chk("Ekip oy vermedi → puanı yok", x["groups"]["team"]["score"] is None)
chk("Çarpan öncesi = 11558/1445 (79.98616/100)", abs(x["base_weighted"] - 11558 / 1445) < EPS, x["base_weighted"])
chk("Tema çarpanı = 134/170 (×0.78824)", abs(x["multiplier"] - 134 / 170) < EPS, x["multiplier"])
chk("Sonuç = 774386/122825 (63.04791/100)", abs(x["weighted"] - 774386 / 122825) < EPS, x["weighted"])
vsm.set_bonus("X", 5)
x = {g["id"]: g for g in s.get_results()["games"]}["X"]
chk("Ek puan 5 → 68.04791/100 (çarpandan sonra)", abs(x["weighted"] * 10 - (774386 / 122825 * 10 + 5)) < 1e-8, x["weighted"] * 10)
vsm.reset_bonus()

# Excel aynı sayıyı 5 basamakla yazmalı
tmp = os.path.join(tempfile.gettempdir(), "jd_verify_hand.xlsx"); s.export_xlsx(tmp)
ws = load_workbook(tmp)["Özet"]
row = [c.value for c in ws[2]]
chk("Excel Sonuç Puanı = 63.04791", row[2] == 63.04791, row[2])
chk("Excel Çarpan Öncesi = 79.98616", row[6] == 79.98616, row[6])
chk("Excel 5 basamak biçimi", ws.cell(row=2, column=3).number_format == "0.00000")


# ───────────────────────── 2) 400 rastgele jam: referansla birebir ─────────────────────────
print("— 2) 400 rastgele jam, bağımsız referansla karşılaştırma —")
rnd = random.Random(20261206)
worst = 0.0; rank_bad = 0; n_games_total = 0; pairs = 0; ties = 0
for trial in range(400):
    cfg = cfg_std(mult=rnd.random() < 0.7, gw=(rnd.randint(0, 100), rnd.randint(0, 100), rnd.randint(0, 100)))
    for c in cfg["categories"]:
        c["weight"] = rnd.randint(0, 50)
        c["enabled"] = rnd.random() < 0.9
    for g in cfg["groups"].values():
        g["enabled"] = rnd.random() < 0.85
    if not any(c["enabled"] for c in cfg["categories"]) or not any(g["enabled"] for g in cfg["groups"].values()):
        continue
    votes = []
    for _ in range(rnd.randint(1, 60)):
        grp = rnd.choice(["jury", "audience", "team"])
        sc = {c["id"]: rnd.randint(1, 10) for c in cfg["categories"] if rnd.random() < 0.9}
        if not sc:
            continue
        votes.append(V(grp, f"g{rnd.randint(1, 8)}", f"v{rnd.randint(1, 12)}", **sc))   # aynı seçmen tekrar oy verebilir
    if not votes:
        continue
    # JamDeck oy kaydını gerçek akıştaki gibi yap: (grup,oyun,seçmen) için son oy geçerli (upsert)
    s = VotingServer(); s.config = cfg; s.votes = []; s._rebuild_index()
    for v in votes:
        key = (v["group"], v["game_id"], v["voter"]); i = s._vote_index.get(key)
        if i is None: s._vote_index[key] = len(s.votes); s.votes.append(dict(v))
        else: s.votes[i]["scores"] = v["scores"]
    ref = reference(cfg, votes)
    got = {g["id"]: g["weighted"] for g in s.get_results()["games"]}
    for gid, r in ref.items():
        n_games_total += 1
        worst = max(worst, abs(float(r) - got.get(gid, float("nan"))))
    # sıralama: referansta A > B ise JamDeck'in listesinde de A, B'den önce olmalı (ikili kontrol)
    pos = {g["id"]: i for i, g in enumerate(s.get_results()["games"])}
    ids = sorted(ref)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            pairs += 1; d = ref[a] - ref[b]
            if d == 0: ties += 1; continue
            if (d > 0) != (pos[a] < pos[b]): rank_bad += 1
chk(f"{n_games_total} oyun sonucu referansla aynı (en büyük fark {worst:.2e})", worst < 1e-8)
chk(f"sıralama: {pairs} oyun çiftinde ters sıralanan yok ({ties} çift tam eşit puanlı)", rank_bad == 0, f"ters: {rank_bad}")


# ───────────────────────── 3) mantık kuralları ─────────────────────────
print("— 3) Mantık kuralları —")
base_votes = [V("jury", "A", "j1", overall=6, fun=6, theme=6, originality=6, art=6, audio=6),
              V("jury", "B", "j1", overall=7, fun=5, theme=8, originality=4, art=6, audio=9),
              V("audience", "A", "a1", overall=5, fun=7, theme=7, originality=6, art=5, audio=4),
              V("audience", "B", "a1", overall=8, fun=8, theme=5, originality=7, art=7, audio=6)]
def res_of(votes, cfg=None):
    return {g["id"]: g["weighted"] for g in jd(cfg or cfg_std(), votes).get_results()["games"]}
r0 = res_of(base_votes)
mono_ok = True
for cid in ("overall", "fun", "theme", "originality", "art", "audio"):
    up = [dict(v, scores=dict(v["scores"])) for v in base_votes]; up[0]["scores"][cid] = 10
    if res_of(up)["A"] < r0["A"] - EPS: mono_ok = False
chk("bir oyu artırmak o oyunun puanını DÜŞÜRMEZ (her kategori)", mono_ok)
up = [dict(v, scores=dict(v["scores"])) for v in base_votes]; up[0]["scores"]["overall"] = 10
chk("bir oyunun oyu değişince DİĞER oyun etkilenmez", abs(res_of(up)["B"] - r0["B"]) < EPS)
chk("oy sırası sonucu değiştirmez", all(abs(res_of(list(reversed(base_votes)))[k] - r0[k]) < EPS for k in r0))
c2 = cfg_std()
for c in c2["categories"]: c["weight"] *= 3
for g in c2["groups"].values(): g["weight"] *= 7
chk("tüm ağırlıkları aynı oranda büyütmek sonucu değiştirmez", all(abs(res_of(base_votes, c2)[k] - r0[k]) < EPS for k in r0))
again = base_votes + [V("jury", "A", "j1", overall=10, fun=10, theme=10, originality=10, art=10, audio=10)]
only = [base_votes[1], base_votes[2], base_votes[3], V("jury", "A", "j1", overall=10, fun=10, theme=10, originality=10, art=10, audio=10)]
s_again = jd(cfg_std(), []);
for v in again:
    key = (v["group"], v["game_id"], v["voter"]); i = s_again._vote_index.get(key)
    if i is None: s_again._vote_index[key] = len(s_again.votes); s_again.votes.append(dict(v))
    else: s_again.votes[i]["scores"] = v["scores"]
chk("aynı kişinin ikinci oyu birincinin YERİNE geçer (eklenmez)",
    abs({g["id"]: g["weighted"] for g in s_again.get_results()["games"]}["A"] - res_of(only)["A"]) < EPS)
all10 = [V("jury", "P", "j1", overall=10, fun=10, theme=10, originality=10, art=10, audio=10)]
all1 = [V("jury", "P", "j1", overall=1, fun=1, theme=1, originality=1, art=1, audio=1)]
chk("hepsi 10 → sonuç tam 100/100", abs(res_of(all10)["P"] * 10 - 100) < EPS)
chk("hepsi 1, tema 1 → 1 × 0.1 = 1/100", abs(res_of(all1)["P"] * 10 - 1) < EPS, res_of(all1)["P"] * 10)
chk("çarpan kapalı: hepsi 1 → 10/100", abs(res_of(all1, cfg_std(mult=False))["P"] * 10 - 10) < EPS)
c3 = cfg_std(); c3["groups"]["audience"]["enabled"] = False
chk("kapalı grubun oyları sayılmaz", abs(res_of(base_votes, c3)["A"] - res_of([v for v in base_votes if v["group"] != "audience"])["A"]) < EPS)


# ───────────────────────── 4) uçtan uca: HTTP ile oy → Excel ─────────────────────────
print("— 4) Uçtan uca: gerçek sunucuya oy, Excel'i referansla karşılaştır —")
cfg = cfg_std(); cfg["rateLimit"] = {"enabled": False}
for g in cfg["groups"].values(): g["access"] = "open"; g["limit"] = 0
srv = VotingServer(); r = srv.start(port=8851, config=cfg)
base = f"http://127.0.0.1:{r['port']}"
tok = {g: t for t, g in srv.tokens.items()}
games = [("e1", "Ayaz"), ("e2", "Buz Devri"), ("e3", "Kar Tanesi"), ("e4", "Tipi")]
rnd = random.Random(7); sent = []
try:
    for gid, name in games:
        srv.set_current({"id": gid, "name": name})
        for grp, n in (("jury", 3), ("audience", 25), ("team", 4)):
            for k in range(n):
                sc = {c["id"]: rnd.randint(1, 10) for c in cfg["categories"]}
                body = json.dumps({"t": tok[grp], "game_id": gid, "voter": f"{grp}{k}", "scores": sc}).encode()
                with urllib.request.urlopen(urllib.request.Request(base + "/api/vote", data=body, headers={"Content-Type": "application/json"})) as resp:
                    assert json.loads(resp.read())["ok"]
                sent.append({"group": grp, "game_id": gid, "voter": f"{grp}{k}", "scores": sc})
    # geçersiz oylar reddedilmeli, kaydedilmemeli
    bad = 0
    for sc in ({"overall": 0}, {"overall": 11}, {"overall": "x"}):
        try:
            urllib.request.urlopen(urllib.request.Request(base + "/api/vote", data=json.dumps({"t": tok["jury"], "game_id": "e1", "voter": "kotu", "scores": sc}).encode(), headers={"Content-Type": "application/json"}))
        except urllib.error.HTTPError as e:
            bad += (e.code == 400)
    chk("geçersiz puanlar (0, 11, 'x') sunucu tarafından reddedildi", bad == 3, bad)
    chk("sunucudaki oy sayısı = gönderilen", len(srv.votes) == len(sent), f"{len(srv.votes)}/{len(sent)}")
    vsm.set_bonus("e3", 7.5, "test")
    ref = reference(cfg, sent, {"e3": 7.5})
    tmp = os.path.join(tempfile.gettempdir(), "jd_verify_e2e.xlsx"); srv.export_xlsx(tmp)
    ws = load_workbook(tmp)["Özet"]
    rows = {rw[1]: rw for rw in ws.iter_rows(min_row=2, values_only=True)}
    name_of = dict(games)
    ok = all(rows[name_of[gid]][2] == round(float(ref[gid]) * 10, 5) for gid in ref)
    chk("Excel 'Sonuç Puanı' = bağımsız referans (5 basamak, 4 oyun)", ok,
        {name_of[g]: (rows[name_of[g]][2], round(float(ref[g]) * 10, 5)) for g in ref})
    excel_order = [rw[1] for rw in ws.iter_rows(min_row=2, values_only=True)]
    ref_order = [name_of[g] for g in sorted(ref, key=lambda k: -ref[k])]
    chk("Excel sıralaması = referans sıralaması", excel_order == ref_order, f"{excel_order}")
    chk("Excel 'Ek Puan' sütunu e3 için 7.5", rows["Kar Tanesi"][4] == 7.5)
finally:
    vsm.reset_bonus(); srv.stop()

print(f"\n{P}/{P+F} passed")
sys.exit(1 if F else 0)
