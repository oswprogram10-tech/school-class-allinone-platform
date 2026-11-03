"""Run inside the deployed Linux image only; creates harmless AV fixtures in /tmp."""
import json
from pathlib import Path
import subprocess
import tempfile


def main():
    if not Path('/usr/bin/clamscan').is_file():raise RuntimeError('Linux verifier image required')
    for command in (['/usr/bin/osslsigncode','--version'],['/usr/bin/apksigner','version'],['/usr/bin/clamscan','--version']):
        result=subprocess.run(command,capture_output=True,text=True,timeout=30)
        if result.returncode:raise RuntimeError('Verifier tool unavailable: '+command[0])
        print(json.dumps({'tool':command[0],'version':result.stdout.strip()[:160]}),flush=True)
    with tempfile.TemporaryDirectory(prefix='tg-av-probe-') as directory:
        root=Path(directory);database=root/'database';database.mkdir()
        update=subprocess.run(['/usr/bin/freshclam','--user=app','--datadir='+str(database),'--log='+str(root/'update.log'),'--stdout'],
                              capture_output=True,text=True,timeout=240)
        if update.returncode or not list(database.glob('daily.*')):
            raise RuntimeError('Fresh antivirus definitions unavailable: '+update.stdout[-800:])
        benign=root/'benign.txt';benign.write_text('ThinkGrow synthetic antivirus check')
        # Official harmless EICAR test string is assembled only inside the remote image.
        eicar=root/'av-test.txt'
        eicar.write_bytes(b'X5O!P%@AP[4\\PZX54(P^)7CC)7}'+b'$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*')
        for fixture,expected in ((benign,0),(eicar,1)):
            result=subprocess.run(['/usr/bin/clamscan','--database='+str(database),str(fixture)],
                                  capture_output=True,text=True,timeout=120)
            if result.returncode!=expected:raise RuntimeError('Antivirus verdict mismatch')
        print(json.dumps({'definitions_current':True,'benign_clean':True,'eicar_blocked':True}),flush=True)


if __name__=='__main__':main()
