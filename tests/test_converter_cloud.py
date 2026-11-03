import io
import unittest
import zipfile
from unittest.mock import Mock, patch
from cloud.converter_cloud import CloudBuilder
from cloud.identity import IdentityError


class RegionalBuildTests(unittest.TestCase):
    def test_regional_build_uses_metadata_id_instead_of_legacy_operation_name(self):
        builder=CloudBuilder.__new__(CloudBuilder)
        builder.project='schoolclassscorecheck';builder.region='us-central1'
        builder.request=Mock(side_effect=[{'status':'WORKING'},{'status':'SUCCESS','results':{'images':[]}}])
        operation={'name':'operations/build/schoolclassscorecheck/opaque',
                   'metadata':{'build':{'id':'2a9d50ee-496f-4c41-9347-614b7a6df90d'}}}
        with patch('cloud.converter_cloud.time.sleep'):
            self.assertEqual(builder.wait_build(operation)['status'],'SUCCESS')
        for call in builder.request.call_args_list:
            self.assertEqual(call.args,('cloudbuild.googleapis.com',
                '/v1/projects/schoolclassscorecheck/locations/us-central1/builds/2a9d50ee-496f-4c41-9347-614b7a6df90d'))

    def test_missing_build_identifier_and_failed_build_are_rejected(self):
        builder=CloudBuilder.__new__(CloudBuilder)
        builder.project='schoolclassscorecheck';builder.region='us-central1';builder.request=Mock(return_value={'status':'FAILURE'})
        with self.assertRaises(IdentityError):builder.wait_build({'name':'operations/build/opaque'})
        builder.request.assert_not_called()
        with self.assertRaises(IdentityError):
            builder.wait_build({'metadata':{'build':{'id':'2a9d50ee-496f-4c41-9347-614b7a6df90d'}}})

    def test_reserved_runtime_is_updated_before_scoped_publication(self):
        builder=CloudBuilder.__new__(CloudBuilder)
        builder.project='schoolclassscorecheck';builder.region='us-central1'
        builder.bucket_name='schoolclassscorecheck-app-converter';builder.bucket=Mock();builder.runtime='isolated-runtime'
        builder.request=Mock(side_effect=[{'name':'build-operation'},{'template':{'serviceAccount':builder.runtime}},
                                        {'name':'update-operation'},{'name':'publish-operation'}])
        immutable='example.test/runtime@sha256:'+'a'*64
        created={'template':{'serviceAccount':builder.runtime,'containers':[{'image':immutable}]},'uri':'https://app.example.test'}
        builder.wait=Mock(side_effect=[created,{**created,'invokerIamDisabled':True}]);builder.wait_build=Mock(return_value={'status':'SUCCESS'})
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w') as archive:archive.writestr('package.json','{"scripts":{"start":"node server.js"}}')
        with patch.dict('os.environ',{'THINKGROW_CONVERTER_NODE_IMAGE':immutable,'THINKGROW_CONVERTER_PACKAGER_SA':'packager','THINKGROW_CONVERTER_HOST_SLOTS':'tg-app-slot-01'}),patch('cloud.server_game_build.verified_image',return_value=immutable):
            self.assertEqual(builder.deploy({'id':'a'*32},raw.getvalue(),'tg-app-slot-01'),created['uri'])
        create=builder.request.call_args_list[2]
        self.assertNotIn('invokerIamDisabled',create.args[3])
        publication=builder.request.call_args_list[3]
        self.assertIn('/services/tg-app-slot-01?updateMask=invokerIamDisabled',publication.args[1])
        self.assertEqual(publication.args[3],{'invokerIamDisabled':True})


if __name__=='__main__':unittest.main()
