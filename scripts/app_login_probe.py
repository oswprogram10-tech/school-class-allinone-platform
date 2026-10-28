"""Real first-party app login checks using only the approved synthetic teacher's session."""
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

import requests

from scripts.firebase_deploy import PROJECT
from scripts.school_signup_release import GcloudClient

ROOT=Path(__file__).resolve().parents[1]

def verify_app_logins(teacher_session,base,teacher_id,school_id,expect):
    services=json.loads((ROOT/'.mece/runs/B21-B22-RELEASE-20261029/services.json').read_text(encoding='utf-8'))
    client=GcloudClient();fixtures=[];session_records=[]
    report={'teacher_b22_sso':False,'teacher_b21_denied':False,'live_school_admin_sso_verified':False,'live_student_sso_verified':False}
    def start(short):
        session=requests.Session();session.cookies.update(teacher_session.cookies)
        origin=services[short]['origin']
        response=session.get(origin+'/api/auth/oidc/start',timeout=45,allow_redirects=False)
        expect(short+' app login starts',response.status_code,302)
        state=parse_qs(urlsplit(response.headers['Location']).query)['state'][0]
        flow=next(cookie.value for cookie in session.cookies if cookie.name==short+'_oidc_flow' and cookie.domain==urlsplit(origin).hostname)
        fixtures.append((short,'authFlows',hashlib.sha256(flow.encode()).hexdigest(),state))
        return session,response.headers['Location']
    def remove_doc(path,predicate):
        row=client.optional('firestore.googleapis.com',path)
        if not row:return
        if not predicate(row.get('fields',{})):raise RuntimeError('App synthetic cleanup ownership mismatch')
        client.request('firestore.googleapis.com',path+'?currentDocument.updateTime='+quote(row['updateTime'],safe=''),'DELETE')
        if client.optional('firestore.googleapis.com',path):raise RuntimeError('App synthetic cleanup read-back failed')
    try:
        cookie=next(cookie for cookie in teacher_session.cookies if cookie.name=='__session' and cookie.domain==urlsplit(base).hostname)
        expect('cloud login cookie remains secure and uses Lax',
            (cookie.secure,cookie._rest.get('SameSite'),cookie.path,cookie.domain_specified),(True,'Lax','/',False))
        for kind in ['all','problem','game']:
            response=teacher_session.get(base+'/api/marketplace/search',params={'type':kind,'page_size':'1'},timeout=45)
            expect('authenticated marketplace '+kind,(response.status_code,isinstance(response.json().get('items'),list)),(200,True))
        denied,target=start('b21');response=denied.get(target,timeout=45,allow_redirects=False)
        expect('teacher cannot enter B21',(response.status_code,response.json().get('error')),(403,'OIDC_ROLE_NOT_ALLOWED'))
        report['teacher_b21_denied']=True
        session,target=start('b22')
        response=session.get(target,timeout=60,allow_redirects=True)
        expect('B22 backchannel callback completes',response.status_code,200)
        origin=services['b22']['origin']
        token=next(cookie.value for cookie in session.cookies if cookie.name=='b22_session' and cookie.domain==urlsplit(origin).hostname)
        session_records.append(('b22','authSessions',hashlib.sha256(token.encode()).hexdigest()))
        actor=session.get(origin+'/api/auth/me',timeout=40).json().get('user',{})
        expect('B22 teacher identity',(actor.get('id'),actor.get('role'),actor.get('school_id')),(teacher_id,'staff',school_id))
        expect('B22 does not expose server roster in identity','roster_snapshot' in actor,False)
        roster=session.get(origin+'/api/staff/source-classes',timeout=40)
        expect('B22 unconfigured synthetic class roster stays empty',(roster.status_code,roster.json().get('classes')),(200,[]))
        forged=session.post(origin+'/api/staff/groups',headers={'Origin':origin},json={
            'source_class_id':'must-not-exist','school_id':'forged-school','title':'must-not-be-created',
            'period':'ELEM_6_TERM_2','assignment_status':'PRE_ASSIGNMENT'},timeout=40)
        expect('B22 forged source class rejected',(forged.status_code,forged.json().get('error')),(403,'ROSTER_CLASS_DENIED'))
        groups=session.get(origin+'/api/staff/groups',timeout=40)
        expect('B22 forged group creates no record',(groups.status_code,groups.json().get('groups')),(200,[]))
        invalid=session.post(origin+'/api/staff/groups',headers={'Origin':'https://wrong.invalid'},json={},timeout=40)
        expect('B22 Origin guard',invalid.status_code,403)
        logout=session.post(origin+'/api/auth/logout',headers={'Origin':origin},json={},timeout=40)
        expect('B22 logout',logout.status_code,200)
        expect('B22 deleted app session rejected',session.get(origin+'/api/auth/me',timeout=40).status_code,401)
        expect('app logout preserves ThinkGrow session',teacher_session.get(base+'/api/essay/session',timeout=40).status_code,200)
        report['teacher_b22_sso']=True
        revoke=teacher_session.post(base+'/api/essay/account',headers={'Origin':base},json={'action':'revoke'},timeout=40)
        expect('synthetic core account revoke',revoke.status_code,200)
        expect('revoked core session rejected',teacher_session.get(base+'/api/essay/session',timeout=40).status_code,401)
    finally:
        for short,collection,identifier,state in fixtures:
            path=f'/v1/projects/{PROJECT}/databases/{services[short]["service"]}/documents/{collection}/{identifier}'
            remove_doc(path,lambda fields:fields.get('state',{}).get('stringValue')==state)
        for short,collection,identifier in session_records:
            path=f'/v1/projects/{PROJECT}/databases/{services[short]["service"]}/documents/{collection}/{identifier}'
            remove_doc(path,lambda fields:fields.get('id',{}).get('stringValue')==teacher_id)
        for collection in ['oidcAuthorizationCodes','oidcAccessTokens']:
            rows=client.request('firestore.googleapis.com',f'/v1/projects/{PROJECT}/databases/(default)/documents:runQuery','POST',{
                'structuredQuery':{'from':[{'collectionId':collection}],
                    'where':{'fieldFilter':{'field':{'fieldPath':'claims.sub'},'op':'EQUAL','value':{'stringValue':teacher_id}}},'limit':50}})
            for item in rows:
                row=item.get('document')
                if row:
                    remove_doc('/v1/'+row['name'],lambda fields:fields.get('claims',{}).get('mapValue',{}).get('fields',{}).get('sub',{}).get('stringValue')==teacher_id)
        report['app_auth_fixtures_cleanup_verified']=True
    return report
