"""Differential fuzz: run same seeded inputs against a checkout, dump results."""
import sys, os, random, json, copy, hashlib, itertools
root, out = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 20000
sys.path.insert(0, root)
import secrets as _secrets
_counter = itertools.count()
_secrets.token_hex = lambda n=4: f"{next(_counter):0{n*2}x}"
from cloud import question_types as qt, learning_analysis as la, problem_packages as pp

rnd = random.Random(20261129)
WORDS = ["사과", "배", "Apple", " apple ", "ａｐｐｌｅ", "", "  ", "1", "0", "참", "거짓", "o", "X", "true", "L1", "R1", "item_1", "i2", "seq3", "3", "가나다", "a b", "A  B"]
JUNK = [None, True, False, 0, 1, -1, 5, 1000, 1001, 2.5, "", "x", [], {}, [1], {"a": 1}, "5"]
def w(): return rnd.choice(WORDS)
def junk(): return copy.deepcopy(rnd.choice(JUNK))

def gen_config(t):
    if t == "true_false":
        return {"correct_answer": rnd.choice([True, False]), "explanation": w(), "max_score": rnd.choice([1, 5, 10, 1000])}
    if t == "multiple_choice":
        n = rnd.randint(1, 7)
        opts = [{"id": rnd.choice([f"o{i}", f"opt_{i+1}", w()]), "text": rnd.choice([f"보기{i}", w()])} for i in range(n)]
        return {"options": opts, "correct_option_id": rnd.choice([o["id"] for o in opts] + ["zz"]), "explanation": w(), "points": rnd.choice([3, 5])}
    if t == "matching":
        n = rnd.randint(1, 9)
        style = rnd.choice(["struct", "struct_corr", "pairs"])
        if style == "pairs":
            return {"pairs": [rnd.choice([{"left_text": f"왼{i}", "right_text": f"오{i}"}, {"left": w(), "right": w()}, {"left_id": f"L{i}", "right_id": f"R{i}", "left_text": f"l{i}", "right_text": f"r{i}"}, "bad"]) for i in range(n)], "points": rnd.choice([1, 2, 3]), "max_score": rnd.choice([None, 1, 10, 100])}
        if style == "struct_corr":
            left = [{"id": f"L{i}", "text": f"왼{i}"} for i in range(n)]; right = [{"id": f"R{i}", "text": f"오{i}"} for i in range(n)]
        else:
            left = [{"id": f"a{rnd.randint(0,99)}x", "text": rnd.choice([f"왼{i}", w()])} for i in range(n)]; right = [{"id": f"b{rnd.randint(0,99)}y", "text": rnd.choice([f"오{i}", w()])} for i in range(n)]
        m = rnd.randint(0, n)
        rr = right[:]; rnd.shuffle(rr)
        pairs = [{"left_id": left[i]["id"], "right_id": rr[i]["id"]} for i in range(m)]
        c = {"left_items": left, "right_items": right, "pairs": pairs, "points_per_pair": rnd.choice([1, 2, 500, 501])}
        if rnd.random() < .4: c["max_score"] = rnd.choice([1, 4, 20, 2000])
        return c
    if t == "ordering":
        n = rnd.randint(1, 9)
        return {"items": [{"id": rnd.choice([f"item_{i}", f"k{i}z", "", "dup", str(i)]), "text": rnd.choice([f"항목{i}", w()])} for i in range(n)], "explanation": w(), "max_score": rnd.choice([5, 8])}
    if t == "short_answer":
        return {"canonical_answer": w(), "acceptable_answers": rnd.choice([[w() for _ in range(rnd.randint(0, 4))], "bad", [1, None, " x "]]), "case_sensitive": rnd.choice([True, False, 0, "y"]), "max_score": rnd.choice([5, 3])}
    if t == "fill_in_blank":
        n = rnd.choice([1, 2, 3, 3, 4, 10, 0, 11])
        return {"blanks": [{"id": rnd.choice([f"b{i+1}", f"b{i+1}", f"b{i+1}", f"q{i}", "dup"]), "canonical_answer": w(), "acceptable_answers": rnd.choice([[w()], [], "bad"]), "max_score": rnd.choice([1, 2, 2, 2, 500, 501, "2"])} for i in range(n)], **({"max_score": rnd.choice([3, 50])} if rnd.random() < .3 else {}), "explanation": w()}
    return {"x": 1}

def mutate(c):
    c = copy.deepcopy(c)
    for _ in range(rnd.randint(0, 2)):
        r = rnd.random()
        if not isinstance(c, dict) or not c: break
        k = rnd.choice(list(c))
        if r < .3: c.pop(k)
        elif r < .6: c[k] = junk()
        elif r < .8 and isinstance(c[k], list) and c[k]:
            i = rnd.randrange(len(c[k]))
            if rnd.random() < .5: c[k][i] = junk()
            elif isinstance(c[k][i], dict) and c[k][i]:
                kk = rnd.choice(list(c[k][i])); c[k][i][kk] = junk() if rnd.random() < .7 else c[k][i].pop(kk) and None
        else: c[rnd.choice(["max_score", "points", "explanation", "points_per_pair"])] = junk()
    return c

def gen_body(config):
    parts = [w()]
    if isinstance(config, dict) and isinstance(config.get("blanks"), list):
        for b in config["blanks"]:
            if isinstance(b, dict):
                parts.append(rnd.choice([f"[[blank:{b.get('id')}]]"] * 6 + ["(      )", "（   ）", "()", ""]))
    return " ".join(parts)

def gen_answer(t, clean):
    r = rnd.random()
    if r < .08: return junk()
    try:
        if t == "true_false": return rnd.choice([{"selected": True}, {"selected": False}, {"selected": "true"}, {}])
        if t == "multiple_choice": return {"selected_option_id": rnd.choice([o["id"] for o in clean["options"]] + ["nope", "", None, 3])}
        if t == "matching":
            L = [x["id"] for x in clean["left_items"]]; R = [x["id"] for x in clean["right_items"]]
            if rnd.random() < .5: pairs = copy.deepcopy(clean["pairs"])
            else: pairs = [{"left_id": rnd.choice(L + ["zz"]), "right_id": rnd.choice(R + ["zz"])} for _ in range(rnd.randint(0, len(L) + 1))]
            if rnd.random() < .2 and pairs: pairs[0] = junk()
            return {"pairs": rnd.choice([pairs, pairs, "bad", None])}
        if t == "ordering":
            ids = [x["id"] for x in clean["items"]]; o = ids[:]
            if rnd.random() < .6: rnd.shuffle(o)
            if rnd.random() < .2: o = o[:-1] + [rnd.choice(["zz", 1])]
            return rnd.choice([{"order": o}, {"ordered_ids": o}, {"item_ids": o}, {"order": "bad"}])
        if t == "short_answer": return rnd.choice([{"text": rnd.choice([clean["canonical_answer"], w()] + clean["acceptable_answers"])}, {"answer": w()}, {"text": 5}, {}])
        if t == "fill_in_blank":
            a = {b["id"]: rnd.choice([b["canonical_answer"], w()] + b["acceptable_answers"] + [3]) for b in clean["blanks"]}
            return rnd.choice([{"blanks": a}, {"answers": a}, {"blanks": [{"id": k, "text": v} for k, v in a.items()]}, {"blanks": "bad"}, a])
    except Exception:
        pass
    return {}

def call(fn, *a, **k):
    try:
        return ["ok", fn(*a, **k)]
    except Exception as e:
        return ["err", type(e).__name__, [repr(x) for x in e.args], getattr(e, "status", None), getattr(e, "code", None)]

TYPES = list(qt.QUESTION_TYPES) + ["bogus"]
h = hashlib.sha256(); nerr = 0; lines = []
def emit(tag, res):
    global nerr
    s = json.dumps([tag, res], ensure_ascii=False, sort_keys=False, default=repr)
    if res[0] == "err": nerr += 1
    lines.append(s)

cleans = []
for i in range(N):
    t = rnd.choice(TYPES)
    cfg = gen_config(t if t != "bogus" else "true_false")
    if rnd.random() < .5: cfg = mutate(cfg)
    if rnd.random() < .02: cfg = junk()
    body = gen_body(cfg)
    cfg_in = copy.deepcopy(cfg)
    res = call(qt.validate_question_config, t, cfg, body)
    emit("v", res); emit("v_in_unchanged", ["ok", cfg == cfg_in])
    if res[0] == "ok" and t != "bogus":
        cleans.append((t, res[1], body))
        for _ in range(3):
            ans = gen_answer(t, res[1]); b2 = rnd.choice(["", w(), body])
            kw = {}
            if rnd.random() < .5: kw = dict(student_id=rnd.choice(["s1", "s2", ""]), assignment_id=rnd.choice(["a1", ""]), problem_id=rnd.choice(["p1", ""]), allow_canonical_matching_ids=rnd.choice([True, False]), matching_id_secret=rnd.choice([None, "sec", b"sec"]))
            qc = res[1] if rnd.random() < .9 else mutate(res[1])
            emit("g", call(qt.auto_grade_answer, t, copy.deepcopy(qc), copy.deepcopy(ans), b2, **kw))
            # also grade the student-projected answer path for matching
    if res[0] == "ok" and t not in ("bogus",):
        prob = {"question_type": t, "question_config": rnd.choice([res[1], json.dumps(res[1], ensure_ascii=False)]), "unit": w(), "body": body}
        if rnd.random() < .1: prob["question_config"] = mutate(res[1])
        raw = {}; members = set()
        for s in range(rnd.randint(0, 8)):
            sid = f"s{s}"
            snap = call(la.response_snapshot, prob, gen_answer(t, res[1]), rnd.choice(["", w()]))
            if snap[0] != "ok": emit("snap", snap); continue
            item = dict(snap[1]); item.update(student=rnd.choice(["가", "나", 3, None]), at=f"2026-11-{s+1:02d}", version=rnd.randint(1, 3), graded=rnd.choice([True, False]), published=rnd.choice([True, False]))
            raw[sid] = item
            if rnd.random() < .85: members.add(sid)
        emit("c", call(la.choice_summary, prob, copy.deepcopy(raw), members))

# problem packages
def resign(m):
    cp = copy.deepcopy(m); cp.pop("manifest", None)
    if isinstance(m.get("manifest"), dict): m["manifest"]["sha256"] = hashlib.sha256(pp.canonical_json(cp).encode()).hexdigest()
ATT = lambda: {"name": rnd.choice(["a.png", "b/c.png", " ", "x.pdf"]), "mime": rnd.choice(["image/png", "application/pdf", "text/html"]), "sha256": rnd.choice(["a" * 64, "A" * 64, "zz"]), "bytes": rnd.choice([1, 1000, 2 * 1024 * 1024, 2 * 1024 * 1024 + 1, 0, "5"])}
def mkpkg(t, clean, body):
    p = {"title": rnd.choice(["제목", "", "<script>x", "t" * 201]), "subject": rnd.choice(["국어", "수학", "", "javascript:x"]), "unit": "단원", "grade": "3", "body": body or "본문",
         "question_type": rnd.choice([t, t, t, t, "essay", "", None, "bogus", 5]), "question_config": rnd.choice([clean, clean, clean, json.dumps(clean, ensure_ascii=False), None, mutate(clean)]),
         "rubrics": rnd.choice([[{"label": "기준", "description": "설명", "max_score": 5}], [], [{"label": "a", "max_score": 3}, {"label": "b", "max_score": "4"}]]),
         "learning": rnd.choice([None, {"a": 1}])}
    att = None
    if rnd.random() < .3: att = [ATT() for _ in range(rnd.randint(0, 6))]
    try:
        return pp.build_problem_package(p, att)
    except Exception:
        return None
built = 0; goodpkgs = []
for t, clean, body in cleans[:6000]:
    pkg = mkpkg(t, clean, body)
    if pkg is None: continue
    built += 1
    r0 = call(pp.validate_problem_package, copy.deepcopy(pkg), rnd.choice(["t1", "t2"]))
    emit("p", r0)
    if r0[0] == "ok": goodpkgs.append(pkg)
    m = copy.deepcopy(pkg)
    r = rnd.random()
    if r < .15 and isinstance(m.get("manifest"), dict): m["manifest"]["sha256"] = "0" * 64
    elif r < .3: m.pop(rnd.choice(list(m)), None)
    elif r < .7 and isinstance(m.get("problem"), dict) and m["problem"]:
        k = rnd.choice(list(m["problem"])); m["problem"][k] = junk(); resign(m)
    elif r < .8: m[rnd.choice(["problem", "rubrics", "format"])] = junk(); resign(m)
    elif isinstance(m.get("manifest"), dict): m["manifest"]["schema_version"] = rnd.choice([0, 1, 7, 8, "1", None])
    emit("pm", call(pp.validate_problem_package, m, "t1"))
    if len(goodpkgs) >= 2 and rnd.random() < .15:
        k = rnd.choice([1, 2, 3, 5, 31])
        items = [copy.deepcopy(rnd.choice(goodpkgs)) for _ in range(k)]
        if rnd.random() < .2: items[0] = copy.deepcopy(m)
        try:
            b = pp.build_problem_bundle(rnd.choice(["묶음", "", None]), items)
        except Exception:
            continue
        if rnd.random() < .1: b["title"] = junk(); resign(b)
        emit("b", call(pp.validate_problem_package, b, "t1"))
open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
import collections
print("cases", len(lines), "errs", nerr, "built_pkgs", built, collections.Counter(json.loads(l)[0] + ":" + json.loads(l)[1][0] for l in lines))
