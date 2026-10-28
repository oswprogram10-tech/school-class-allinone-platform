const {Firestore}=require('@google-cloud/firestore');
const projectId = process.env.GOOGLE_CLOUD_PROJECT;
const databaseId = 'b22-transition-support';
const runId = process.env.APP_CANARY_RUN_ID || '';
if (!projectId || !/^app-integration-[a-f0-9]{32}$/.test(runId)) throw new Error('CANARY_CONFIG_INVALID');
const db = new Firestore({projectId, databaseId});
const ref = db.collection('integrationCanaries').doc(runId);
let phase = 'own-create';
async function main() {
  try {
    await ref.create({synthetic:true,run_id:runId});
    phase='own-read'; const own=await ref.get();
    if (!own.exists || own.data().run_id!==runId) throw new Error('CANARY_READ_FAILED');
    for (const forbidden of ['(default)', 'b21-school-operations']) {
      phase='deny-'+forbidden;
      const other=new Firestore({projectId,databaseId:forbidden});
      try {
        try { await other.collection('integrationCanaries').doc(runId).get(); }
        catch(error) { if(error.code===7) continue; throw error; }
        throw new Error('CROSS_DATABASE_ACCESS_ALLOWED');
      } finally { await other.terminate(); }
    }
  } finally {
    const remaining=await ref.get();
    if(remaining.exists) {
      if(remaining.data().synthetic!==true || remaining.data().run_id!==runId) throw new Error('CANARY_CLEANUP_OWNERSHIP');
      await ref.delete({lastUpdateTime:remaining.updateTime});
    }
    if((await ref.get()).exists) throw new Error('CANARY_CLEANUP_FAILED');
    await db.terminate();
  }
  console.log(JSON.stringify({passed:true,database:databaseId,own_read_write:true,cross_database_denied:true,cleanup_verified:true}));
}
main().catch(error=>{console.error(JSON.stringify({passed:false,phase,code:error.code||'CANARY_FAILED'}));process.exitCode=1;});
