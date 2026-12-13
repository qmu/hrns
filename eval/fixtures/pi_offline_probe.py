from pathlib import Path
import os,sys,json,subprocess,time,platform,statistics,hashlib,tarfile
root=Path(sys.argv[1]); measurements=[]
def optional(path):
 try:return Path(path).read_text().replace('\0','').strip()
 except OSError:return None
metadata={'model':optional('/proc/device-tree/model'),'kernel':platform.release(),'machine':platform.machine(),'cpu_count':os.cpu_count(),'os_release':optional('/etc/os-release'),'meminfo_before':optional('/proc/meminfo'),'cpu_pressure':optional('/proc/pressure/cpu'),'memory_pressure':optional('/proc/pressure/memory'),'tools':{}}
for name in ['hrns-0.1.0-linux-arm64-standard','hrns-0.1.0-linux-arm64-minimum']:
 archive=root/(name+'.tar.gz')
 with tarfile.open(archive) as tar:tar.extractall(root,filter='data')
 bundle=root/name; manifest=json.loads((bundle/'manifest.json').read_text())
 for item in manifest['files']:
  data=(bundle/item['path']).read_bytes()
  assert len(data)==item['bytes'] and hashlib.sha256(data).hexdigest()==item['sha256']
(root/'hold.lua').write_text('hrns.on("done", function() host.sleep(500) end)\n')
env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'}
for rep in range(5):
 profiles=['minimum','standard'] if rep%2==0 else ['standard','minimum']
 for profile in profiles:
  bundle=root/('hrns-0.1.0-linux-arm64-'+profile)
  for instrumented in [False,True]:
   workspace=root/f'{profile}-{rep}-{instrumented}';workspace.mkdir(mode=0o700)
   command=[str(bundle/'bin/hrns'),'--root',str(workspace),'--fixture',str(bundle/'examples/offline.json'),'--json']
   if instrumented:command+=['--plugin',str(root/'hold.lua')]
   command+=['-p','Offline physical Pi verification']
   out=workspace/'worker.stdout';err=workspace/'worker.stderr'
   item={'profile':profile,'repetition':rep,'instrumented_completion_hold_ms':500 if instrumented else 0,'binary_sha256':hashlib.sha256((bundle/'bin/hrns').read_bytes()).hexdigest()}
   peaks={};samples=0;started=time.monotonic();timed_out=False
   with out.open('wb') as stdout,err.open('wb') as stderr:
    process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,env=env)
    while process.poll() is None:
     if time.monotonic()-started>15:process.kill();timed_out=True;break
     if instrumented:
      status=optional(f'/proc/{process.pid}/status')
      if status and 'Name:\thrns\n' in status+'\n':
       samples+=1
       for line in status.splitlines():
        parts=line.split()
        if parts and parts[0] in ['VmRSS:','VmHWM:','VmSwap:'] and len(parts)==3 and parts[2]=='kB':
         key=parts[0][:-1];peaks[key]=max(peaks.get(key,0),int(parts[1])*1024)
     time.sleep(.005)
    process.wait(timeout=3)
   item.update(exit_code=process.returncode,timed_out=timed_out,wall_seconds=time.monotonic()-started,proc_status_samples=samples,observed_peak_bytes=peaks)
   effects=(workspace/'hello.txt').exists() and (workspace/'hello.txt').read_bytes()==b'Hello from hrns.\n'
   events=[]
   try:events=[json.loads(x) for x in out.read_bytes().splitlines()]
   except ValueError:pass
   done=any(x.get('event',x).get('type')=='done' for x in events)
   item.update(expected_file_verified=effects,done_event=done,passed=not timed_out and process.returncode==0 and effects and done)
   if instrumented:item['memory_measured']=samples>0 and peaks.get('VmHWM',0)>0
   measurements.append(item)
metadata['meminfo_after']=optional('/proc/meminfo')
report={'kind':'physical_pi_offline_worker_smoke','host':'rpi-zero2-01','physical_pi_tested':True,'metadata':metadata,'measurements':measurements,'all_smokes_passed':all(x['passed'] for x in measurements),'all_instrumented_memory_measured':all(x.get('memory_measured',True) for x in measurements),'live_model_requests':0,'credentials_transferred':False,'system_packages_installed':False,'limitations':['Fixed offline write/read fixture; no live model, growing conversation or arbitrary tool workload.','Memory sampled from each worker /proc/PID/status after exec; 500ms trusted completion hold aids observation.','Separate uninstrumented samples measure whole command elapsed time without the hold; process polling has up to about 5ms resolution.','No cache flush, no swap disabling, no CPU governor changes; shared machine conditions are recorded.','Per-process VmHWM differs from prior aggregate cgroup memory accounting; no direct memory improvement ratio.','No host OpenCode quality equivalence or formal p95 gate is established.']}
(root/'report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
