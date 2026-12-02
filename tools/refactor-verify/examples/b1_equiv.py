import ast, inspect, subprocess, importlib, textwrap
G1=["_teacher_id","_teacher_uid","_require_teacher_class","_require_student_class","_audit"]
G2=["_teacher_uid","_teacher_class","_student_class","_class_name","_member_ok","_audit"]
T={"ai_tutoring":("StudentAiTutoringService",G1),"class_focus_mode":("ClassFocusModeService",G1),
"class_showcase":("ClassShowcaseService",G1),"interactive_materials":("InteractiveMaterialsService",G1),
"class_point_store":("ClassPointStoreService",G2),"seating_chart":("SeatingChartService",G2),
"wellbeing":("WellbeingService",["_student_class","_member_ok","_audit","_teacher_uid"])}
def norm(fn):
    t=ast.parse(textwrap.dedent(fn))
    for n in ast.walk(t):
        if isinstance(n,(ast.FunctionDef,)):
            n.returns=None
            for a in n.args.args+n.args.kwonlyargs: a.annotation=None
    return ast.dump(t)
ok=True
for mod,(cls,names) in T.items():
    src=subprocess.check_output(["git","show","main:cloud/%s.py"%mod],text=True)
    tree=ast.parse(src)
    orig={}
    for c in tree.body:
        if isinstance(c,ast.ClassDef) and c.name==cls:
            for f in c.body:
                if isinstance(f,ast.FunctionDef): orig[f.name]=norm(ast.get_source_segment(src,f))
    C=getattr(importlib.import_module("cloud."+mod),cls)
    for n in names:
        new=norm(inspect.getsource(getattr(C,n)))
        r=orig[n]==new; ok&=r
        print(mod,cls,n,"SAME" if r else "DIFF")
print("ALL SAME" if ok else "MISMATCH")
