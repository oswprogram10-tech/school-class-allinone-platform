"""Real transactional catalog/version/privacy acceptance checks, synthetic text only."""
import copy
import json
import sqlite3
import unittest
from contextlib import closing
import test_essay_workflow as fixture
from 서버.essay_service import EssayService, EssayError, SCHEMA_VERSION
from 서버 import essay_ops
from 서버.essay_curriculum import REVIEW_KEYS


def package(count=1):
    return {'format':'think-grow-curriculum/v1','release':{
        'title':'합성 교육과정 시험 자료','edition':'synthetic-1','source_title':'공식 자료가 아닌 시험용 문서',
        'source_url':'https://example.org/synthetic-source','source_file_sha256':'a'*64,
        'license_name':'합성 시험 문구','license_url':'https://example.org/synthetic-license',
        'review_note':'교사만 볼 합성 검수 기록'},
        'standards':[{'code':'SYN-'+str(i).zfill(3),'body':'시험용 관찰 근거 '+str(i),'subject':'과학','grade_band':'합성 학년군',
                      'content_area':'관찰','source_location':'합성 문서 '+str(i)+'쪽'} for i in range(count)]}


class CurriculumTests(unittest.TestCase):
    setUp=fixture.EssayWorkflowTests.setUp
    tearDown=fixture.EssayWorkflowTests.tearDown
    http=fixture.EssayWorkflowTests.http

    def load(self, actor='t', document=None):
        document=document or package()
        preview=self.store.curriculum_preview(actor,{'package':document})
        result=self.store.curriculum_import(actor,{'package':document,'reviewed':True,'preview_hash':preview['preview_hash']})
        return result,self.store.curriculum_search(actor,release_id=result['id'])['standards']

    def learning_problem(self, standard=None, reviewed=True, previous=None):
        payload={'problem':{'title':'이중 기준 합성 문항','subject':'과학','body':'관찰한 근거를 설명하세요.','model_answer':'숨길 정답'},
            'rubrics':[{'label':'근거','description':'숨길 교사용 판단 근거','level_guide':{'0':'숨길 교사용 수준 기준','2':'완성'},
                        'student_description':'내가 살펴본 것과 생각을 연결해 보아요.','max_score':2}],
            'learning':{'standard_ids':[standard] if standard else [],'review':{k:reviewed for k in REVIEW_KEYS}}}
        if previous:payload['problem']['id']=previous
        return payload

    def test_preview_is_non_mutating_and_import_is_explicit_idempotent_scoped(self):
        doc=package();preview=self.store.curriculum_preview('t',{'package':doc})
        self.assertEqual(self.store.curriculum_search('t')['total'],0)
        for payload in [{'package':doc,'preview_hash':preview['preview_hash']},
                        {'package':doc,'reviewed':True,'preview_hash':'wrong'}]:
            with self.assertRaises(EssayError):self.store.curriculum_import('t',payload)
        first,_=self.load(document=doc);second,_=self.load(document=doc)
        self.assertTrue(first['created']);self.assertFalse(second['created']);self.assertEqual(first['id'],second['id'])
        with self.assertRaises(EssayError):self.store.curriculum_import('other',{'package':doc,'reviewed':True,'preview_hash':preview['preview_hash']})
        self.assertEqual(self.store.curriculum_search('other')['total'],0)
        with self.assertRaises(EssayError):self.store.curriculum_search(self.sid)

    def test_bad_sources_duplicate_codes_and_oversized_records_are_rejected(self):
        for url in ['javascript:alert(1)','http://example.org/x','https://user:secret@example.org/x','https://example.org/x#secret']:
            bad=package();bad['release']['source_url']=url
            with self.assertRaises(EssayError):self.store.curriculum_preview('t',{'package':bad})
        for mutate in [lambda p:p['standards'].append(copy.deepcopy(p['standards'][0])),
                       lambda p:p['release'].update(source_file_sha256='not-a-hash'),
                       lambda p:p['standards'][0].update(body='x'*4001),
                       lambda p:p.update(extra='unrecognized')]:
            bad=package();mutate(bad)
            with self.assertRaises(EssayError):self.store.curriculum_preview('t',{'package':bad})
        self.assertEqual(self.store.curriculum_search('t')['total'],0)

    def test_search_filters_paginates_and_keeps_edition_versions(self):
        self.load(document=package(101))
        first=self.store.curriculum_search('t');self.assertEqual(len(first['standards']),100);self.assertEqual(first['next_offset'],100)
        self.assertEqual(len(self.store.curriculum_search('t',offset='100')['standards']),1)
        self.assertEqual(self.store.curriculum_search('t',query='SYN-100')['total'],1)
        self.assertEqual(self.store.curriculum_search('t',subject='수학')['total'],0)
        revised=package();revised['release']['edition']='synthetic-2';self.load(document=revised)
        self.assertEqual(len(self.store.curriculum_search('t')['releases']),2)

    def test_student_view_uses_easy_criteria_and_hides_all_teacher_material(self):
        _,standards=self.load();p=self.store.problem('t',self.learning_problem(standards[0]['id']))
        aid=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})['id']
        data=self.store.detail(self.sid,aid)['problem'];raw=json.dumps(data,ensure_ascii=False)
        for hidden in ['숨길 정답','숨길 교사용 판단 근거','숨길 교사용 수준 기준','교사만 볼 합성 검수 기록']:
            self.assertNotIn(hidden,raw)
        self.assertEqual(data['rubrics'][0]['student_description'],p['rubrics'][0]['student_description'])
        self.assertEqual(data['learning']['standards'][0]['code'],'SYN-000')
        self.assertIn('숨길 교사용 판단 근거',json.dumps(self.store.submissions('t',aid),ensure_ascii=False))

    def test_edit_is_copy_on_write_and_old_assignment_never_relinks(self):
        _,standards=self.load();p=self.store.problem('t',self.learning_problem(standards[0]['id']))
        aid=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})['id']
        old=self.store.detail(self.sid,aid)['problem'];changed=self.learning_problem(previous=p['id'])
        changed['rubrics'][0]['student_description']='새 버전의 쉬운 문장';new=self.store.problem('t',changed)
        self.assertEqual(new['version'],2);self.assertNotEqual(new['id'],p['id'])
        self.assertEqual(self.store.detail(self.sid,aid)['problem'],old)

    def test_unreviewed_or_blank_easy_criteria_cannot_publish_any_route(self):
        p=self.store.problem('t',self.learning_problem(reviewed=False))
        with self.assertRaises(EssayError):self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})
        draft=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id'],'draft':True})
        with self.assertRaises(EssayError):self.store.assignment_state('t',{'assignment_id':draft['id'],'state':'published'})
        with self.store.read_connection() as db:before=db.execute('SELECT count(*) FROM assignments').fetchone()[0]
        with self.assertRaises(EssayError):self.store.bundle('t',{'class_id':self.class_id,'problem_ids':[self.problem['id'],p['id']],'title':'원자적 묶음'})
        with self.store.read_connection() as db:self.assertEqual(db.execute('SELECT count(*) FROM assignments').fetchone()[0],before)
        bad=self.learning_problem();bad['rubrics'][0]['student_description']='';blank=self.store.problem('t',bad)
        with self.assertRaises(EssayError):self.store.assignment('t',{'class_id':self.class_id,'problem_id':blank['id']})

    def test_catalog_ownership_subject_and_legacy_client_are_enforced_atomically(self):
        _,standards=self.load('other')
        with self.assertRaises(EssayError):self.store.problem('t',self.learning_problem(standards[0]['id']))
        _,mine=self.load();bad=self.learning_problem(mine[0]['id']);bad['problem']['subject']='수학'
        with self.assertRaises(EssayError):self.store.problem('t',bad)
        p=self.store.problem('t',self.learning_problem(mine[0]['id']))
        for key in ['id','clone_from']:
            legacy={'problem':{'title':'잘못된 복제','subject':'과학','body':'테스트'},'rubrics':[{'label':'요소','max_score':2}]}
            if key=='id':legacy['problem'][key]=p['id']
            else:legacy[key]=p['id']
            with self.assertRaises(EssayError):self.store.problem('t',legacy)
        with self.store.read_connection() as db:self.assertEqual(db.execute('SELECT status FROM problems WHERE id=?',(p['id'],)).fetchone()[0],'draft')

    def test_archival_stops_new_deployments_not_historical_student_access(self):
        release,standards=self.load();p=self.store.problem('t',self.learning_problem(standards[0]['id']))
        aid=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})['id'];old=self.store.detail(self.sid,aid)
        with self.assertRaises(EssayError):self.store.curriculum_archive('other',{'id':release['id'],'archived':True})
        self.store.curriculum_archive('t',{'id':release['id'],'archived':True})
        self.assertEqual(self.store.curriculum_search('t')['total'],0)
        self.assertEqual(self.store.detail(self.sid,aid),old)
        with self.assertRaises(EssayError):self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})
        self.store.curriculum_archive('t',{'id':release['id'],'archived':False})
        self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})

    def test_schema5_migration_and_backup_preserve_old_originals_and_reenter_safely(self):
        before=essay_ops.inspect(self.path)['records_sha256']
        with self.store.connection() as db:
            db.execute('DROP TABLE problem_learning_specs');db.execute('DROP TABLE standards');db.execute('DROP TABLE curriculum_releases')
            db.execute('DELETE FROM foundation_migrations WHERE version=6');db.execute("UPDATE schema_meta SET value='5' WHERE key='schema_version'")
        self.store=EssayService(self.path);EssayService(self.path)
        self.assertEqual(essay_ops.inspect(self.path)['records_sha256'],before)
        self.assertEqual(essay_ops.inspect(self.path)['schema_version'],SCHEMA_VERSION)
        files=list((self.path.parent/'backups').glob(f'*before-schema{SCHEMA_VERSION}*'));self.assertEqual(len(files),1)
        with closing(sqlite3.connect(files[0])) as db:self.assertEqual(db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0],'5')
        self.load();out=self.path.parent/'backup.sqlite3';essay_ops.backup(self.path,out)
        self.assertEqual(essay_ops.inspect(out)['foundation_sha256'],essay_ops.inspect(self.path)['foundation_sha256'])

    def test_http_teacher_only_catalog_and_template_round_trip(self):
        with self.store.connection() as db:self.store.credential(db,'t','synthetic-catalog-teacher','synthetic-password')
        h,_=self.http('login',{'login':'synthetic-catalog-teacher','password':'synthetic-password'});cookie=h.response_headers['Set-Cookie'].split(';')[0]
        h,preview=self.http('curriculum-preview',{'package':package()},cookie);self.assertEqual(h.status,200)
        h,result=self.http('curriculum-import',{'package':preview['package'],'preview_hash':preview['preview_hash'],'reviewed':True},cookie);self.assertEqual(h.status,200)
        h,data=self.http('curriculum?query=SYN',cookie=cookie,method='GET');self.assertEqual(data['total'],1)
        h,_=self.http('login',{'login':self.student['login'],'password':self.student['code']});student_cookie=h.response_headers['Set-Cookie'].split(';')[0]
        for route in ['curriculum','curriculum?selected='+data['standards'][0]['id']]:
            h,_=self.http(route,cookie=student_cookie,method='GET');self.assertEqual(h.status,403)
        doc={'rubrics':self.learning_problem()['rubrics'],'evaluation_mode':'score'}
        self.store.library_save('t',{'kind':'rubric','title':'이중 기준','document':doc})
        self.assertEqual(self.store.library('t','rubric')[0]['document'],doc)
        doc['rubrics'][0]['student_description']={}
        with self.assertRaises(EssayError):self.store.library_save('t',{'kind':'rubric','title':'잘못된 기준','document':doc})

    def test_scoped_teacher_cannot_close_a_bundle_containing_another_subject(self):
        math=self.store.problem('t',{'problem':{'title':'합성 수학','subject':'수학','body':'설명'},'rubrics':[{'label':'이유','max_score':2}]})
        self.store.bundle('t',{'class_id':self.class_id,'problem_ids':[self.problem['id'],math['id']],'title':'교과 혼합 합성 묶음'})
        with self.store.connection() as db:self.store.credential(db,'other','synthetic-delegate','synthetic-password')
        self.store.grant_save('t',{'class_id':self.class_id,'login':'synthetic-delegate','subjects':['과학'],'actions':['read','assign'],'revision':0})
        assignment=next(a for a in self.store.assignments('other') if a.get('bundle'))
        for state in ['closed','ended','published']:
            with self.assertRaises(EssayError):self.store.assignment_state('other',{'assignment_id':assignment['id'],'state':state})
        with self.store.read_connection() as db:
            self.assertEqual({r[0] for r in db.execute('SELECT status FROM assignments WHERE id IN (SELECT assignment_id FROM essay_bundle_items)')},{'published'})


    def test_a05_official_claims_and_unverified_material_are_not_trusted(self):
        claimed=package();claimed['release']['review_status']='official_approved'
        preview=self.store.curriculum_preview('t',{'package':claimed})
        self.assertEqual(preview['package']['release']['review_status'],'reviewed')
        imported=self.store.curriculum_import('t',{'package':preview['package'],'reviewed':True,'preview_hash':preview['preview_hash']})
        listed=self.store.curriculum_search('t',release_id=imported['id'])
        self.assertEqual(listed['releases'][0]['document']['review_status'],'reviewed')
        self.assertNotIn('official_approved',json.dumps(listed,ensure_ascii=False))

        unverified=package(2);unverified['release']['edition']='synthetic-unverified'
        unverified['release']['review_status']='unverified'
        _,blocked=self.load(document=unverified)
        with self.assertRaises(EssayError) as ctx:
            self.store.problem('t',self.learning_problem(blocked[0]['id']))
        self.assertEqual(ctx.exception.status,409)
        self.assertIn('검수 상태가 확인되지 않은',str(ctx.exception))

        _,usable=self.load(document=package(3))
        standard_id=usable[0]['id']
        p=self.store.problem('t',self.learning_problem(standard_id))
        aid=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})['id']
        draft=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id'],'draft':True})['id']
        self.store.save(self.sid,{'assignment_id':aid,'body':'합성 제출 답안','expected_version':0,'submit':True})
        before=self.store.learning_analysis('t',self.class_id)
        self.assertIn(standard_id,{row['id'] for row in before['standards_progress']})
        self.assertTrue(any(row['standard_id']==standard_id for row in before['student_evidence']))
        # Legacy rows can predate the gate: flip only the released status, then
        # confirm analysis and later deployment refuse the unverified material.
        with self.store.connection() as db:
            row=db.execute('SELECT id,document FROM curriculum_releases WHERE owner_id=? AND id IN (SELECT release_id FROM standards WHERE id=?)',('t',standard_id)).fetchone()
            document=json.loads(row['document']);document['review_status']='unverified'
            db.execute('UPDATE curriculum_releases SET document=? WHERE id=?',
                       (json.dumps(document,ensure_ascii=False,sort_keys=True,separators=(',',':')),row['id']))
        after=self.store.learning_analysis('t',self.class_id)
        self.assertNotIn(standard_id,{row['id'] for row in after['standards_progress']})
        self.assertFalse(any(row['standard_id']==standard_id for row in after['student_evidence']))
        with self.assertRaises(EssayError) as publish:
            self.store.assignment_state('t',{'assignment_id':draft,'state':'published'})
        self.assertEqual(publish.exception.status,409)
        with self.assertRaises(EssayError):
            self.store.problem('t',self.learning_problem(standard_id))

if __name__=='__main__':unittest.main()
