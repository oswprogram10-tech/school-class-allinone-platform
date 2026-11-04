"""Student-only, positively projected and signed prepared lessons. No answer export."""
import base64
import hashlib
import hmac
import json
import re
import time
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from .identity import IdentityError
from .offline_devices import APPS, WEEK, invalid, text, uuid_text, encode
from .assessment_data import student_problem, _compute_state

DOMAIN=b"thinkgrow.lesson-request.v1\0"

def compact(value):return json.dumps(value,ensure_ascii=False,separators=(",", ":"))
def milliseconds(value):
    if value is None or value=="":return None
    try:
        d=datetime.fromisoformat(value.replace("Z","+00:00")) if isinstance(value,str) else value
        if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
        return int(d.timestamp()*1000)
    except (ValueError,TypeError,AttributeError):raise invalid() from None

def string(value,limit=32768):
    if not isinstance(value,str) or len(value.encode("utf-8"))>limit or "\0" in value:raise invalid()
    return value

def project_items(items):
    if not isinstance(items,list) or not 1<=len(items)<=64:raise invalid()
    result=[{"id":text(i.get("id")),"text":string(i.get("text",""),8192)} for i in items if isinstance(i,dict)]
    if len(result)!=len(items) or len({i["id"] for i in result})!=len(result):raise invalid()
    return result

def project_question(raw,actor,assignment_id,secret):
    if any(raw.get(k) for k in ("attachments","files","media","materials","resources","required_files","stimulus_files","game","games","game_dependencies")):
        raise IdentityError("첨부·게임 자료가 필요한 수업은 준비 기능 연결 후 사용할 수 있습니다.",409,"OFFLINE_REQUIRED_CONTENT_UNSUPPORTED")
    if re.search(r"<(?:img|audio|video|iframe|object)\b|!\[[^\]]*\]\(", str(raw.get("body",raw.get("prompt",""))), re.I):
        raise IdentityError("필수 미디어 자료를 기기에 준비할 수 없습니다.",409,"OFFLINE_REQUIRED_CONTENT_UNSUPPORTED")
    safe=student_problem(raw,student_id=actor["id"],assignment_id=assignment_id,matching_id_secret=secret)
    kind=safe.get("question_type","essay");config=safe.get("question_config") or {}
    content={"kind":kind}
    if kind=="essay":
        limit=safe.get("char_limit") or 100000
        if type(limit) is not int or not 1<=limit<=100000:raise invalid()
        content.update(min_length=0,max_length=limit)
    elif kind=="true_false":pass
    elif kind=="multiple_choice":content["options"]=project_items(config.get("options"))
    elif kind=="matching":
        content.update(left=project_items(config.get("left_items")),right=project_items(config.get("right_items")))
    elif kind=="ordering":
        # Canonical ordered IDs can reveal the solution. Replace every ID with a
        # keyed, account/assignment/problem-bound opaque ID before export.
        items=project_items(config.get("items"));secret=secret.encode() if isinstance(secret,str) else secret
        if not secret:raise RuntimeError("Ordering projection requires a private ID secret")
        for item in items:
            item["id"]="oi_"+hmac.new(secret,compact(["offline-ordering-v1",actor["id"],assignment_id,raw.get("id",""),item["id"]]).encode(),hashlib.sha256).hexdigest()[:32]
        content["items"]=items
    elif kind=="short_answer":content["max_length"]=10000
    elif kind=="fill_in_blank":
        blanks=config.get("blanks")
        if not isinstance(blanks,list) or not 1<=len(blanks)<=64:raise invalid()
        content["blanks"]=[text(b.get("id")) for b in blanks]
        if len(set(content["blanks"]))!=len(blanks):raise invalid()
    else:raise IdentityError("이 문항 유형은 설치판 준비를 아직 지원하지 않습니다.",409,"OFFLINE_QUESTION_UNSUPPORTED")
    prompt=string(safe.get("prompt",safe.get("body","")))
    support=[]
    for rubric in safe.get("rubrics",[]):
        label=string(rubric.get("label",""),1024);description=string(rubric.get("student_description",""),8192)
        if label or description:support.append(label+(": "+description if description else ""))
    learning=safe.get("learning") or {}
    for standard in learning.get("standards",[]):
        support.append(string(standard.get("code",""),512)+" "+string(standard.get("body",""),8192))
    scaffold=learning.get("scaffold") or {}
    for key,label in (("keywords","핵심 낱말"),("sentence_starters","문장 시작 도우미")):
        words=scaffold.get(key,[])
        if not isinstance(words,list):raise invalid()
        if words:support.append(label+": "+" / ".join(string(word,2048) for word in words))
    if scaffold.get("graphic_organizer"):support.append("생각 정리: "+string(scaffold["graphic_organizer"],8192))
    if support:prompt+="\n\n학습 도움과 공개 기준\n"+"\n".join(support)
    return {"title":string(safe.get("title",""),512),"prompt":string(prompt),
            "hint":string(safe.get("hint",""),8192),"content":content}

def package_public(scope,question,assignment):
    return {**scope,**question,"starts_ms":milliseconds(assignment.get("starts_at")),
            "due_ms":milliseconds(assignment.get("due_at")),"allow_late":assignment.get("allow_late") is True}

def package_revision(public):
    return hashlib.sha256(compact(public).encode()).hexdigest()

def authenticate(devices,envelope):
    devices.ready()
    if not isinstance(envelope,dict) or set(envelope)!={"credential","payload","proof"}:raise invalid()
    signed=envelope["credential"]
    if not isinstance(signed,dict) or set(signed)!={"key_id","payload","signature"} or signed["key_id"]!=devices.key_id:raise invalid()
    current=int(time.time()*1000)
    try:
        raw=string(signed["payload"],100000);signature=base64.b64decode(signed["signature"],validate=True)
        devices.signer.public_key().verify(signature,b"thinkgrow.credential.v1\0"+raw.encode())
        grant=json.loads(raw)
        if (grant["protocol"]!=1 or grant["app_id"]!=APPS["student"] or not grant["issued_ms"]<=current<grant["expires_ms"]
                or not 0<grant["expires_ms"]-grant["issued_ms"]<=WEEK):raise ValueError()
        payload=string(envelope["payload"],16384);data=json.loads(payload)
        if not isinstance(data,dict) or set(data)!={"protocol","action","app_id","subject_id","device_id","issued_ms","request_id","assignment_ids"}:raise ValueError()
        if (data["protocol"]!=1 or data["action"]!="prepare_lessons" or data["app_id"]!=grant["app_id"] or data["subject_id"]!=grant["subject_id"]
                or data["device_id"]!=grant["device_id"] or type(data["issued_ms"]) is not int or abs(current-data["issued_ms"])>300000):raise ValueError()
        uuid_text(data["request_id"])
        Ed25519PublicKey.from_public_bytes(base64.b64decode(grant["device_public_key"],validate=True)).verify(base64.b64decode(envelope["proof"],validate=True),DOMAIN+payload.encode())
    except Exception:
        raise IdentityError("기기 자격과 시간을 확인해 주세요.",403,"OFFLINE_DEVICE_PROOF_REJECTED") from None
    device=devices.db.collection("offlineDevices").document(uuid_text(grant["device_id"])).get()
    device=device.to_dict() if device.exists else {}
    if device.get("revoked") or any(device.get(k)!=v for k,v in {"app_id":grant["app_id"],"subject_id":grant["subject_id"],"public_key":grant["device_public_key"],"epoch":grant["epoch"]}.items()):
        raise IdentityError("기기 등록을 갱신해 주세요.",403,"OFFLINE_DEVICE_REVOKED")
    actor=devices.current("student",grant["subject_id"])
    ids=data["assignment_ids"]
    if not isinstance(ids,list) or not 1<=len(ids)<=16 or any(not isinstance(v,str) for v in ids) or len(set(ids))!=len(ids):raise invalid()
    for assignment in ids:
        text(assignment)
        if not any(s.get("assignment_id")==assignment for s in grant["scopes"]):raise IdentityError("등록한 수업만 준비할 수 있습니다.",403,"OFFLINE_SCOPE_DENIED")
    return actor,grant,ids,current

def prepare(devices,envelope):
    actor,grant,ids,current=authenticate(devices,envelope);result=[]
    assessment=devices.assessment()
    for assignment_id in ids:
        assignment,raw=assessment._authorize_student_assignment(actor,assignment_id)
        state=_compute_state(assignment,datetime.now(timezone.utc))
        if state!="active" or assignment.get("status") in {"draft","archived","closed","ended"}:raise IdentityError("현재 열린 수업만 기기에 준비할 수 있습니다.",409,"OFFLINE_LESSON_NOT_OPEN")
        scope=devices.scopes(actor,[assignment_id])[0]
        if not any(s==scope for s in grant["scopes"]):raise IdentityError("수업 연결이 변경되었습니다. 기기 자격을 갱신하세요.",403,"OFFLINE_SCOPE_DENIED")
        question=project_question(raw,actor,assignment_id,assessment.matching_id_secret())
        public=package_public(scope,question,assignment)
        revision=package_revision(public)
        lesson={"protocol":1,"app_id":APPS["student"],"subject_id":actor["id"],"device_id":grant["device_id"],"credential_epoch":grant["epoch"],
                "issued_ms":current,"expires_ms":grant["expires_ms"],"package_revision":revision,**public}
        payload=compact(lesson)
        if len(payload.encode())>131072:raise IdentityError("수업 자료 크기를 확인해 주세요.",413,"OFFLINE_LESSON_TOO_LARGE")
        result.append({"key_id":devices.key_id,"payload":payload,"signature":encode(devices.signer.sign(b"thinkgrow.lesson.v1\0"+payload.encode()))})
    if len(compact(result).encode())>1048576:raise IdentityError("수업을 나눠 준비해 주세요.",413,"OFFLINE_LESSON_TOO_LARGE")
    return {"lessons":result}
