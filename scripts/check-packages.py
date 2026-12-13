"""Install local artifacts in disposable environments and validate the documented path."""
import argparse,json,os,pathlib,subprocess,sys,zipfile,hashlib
p=argparse.ArgumentParser();p.add_argument('--out',required=True);p.add_argument('--previous-wheel',required=True);args=p.parse_args()
source=pathlib.Path(__file__).resolve().parents[1];base=pathlib.Path(args.out).resolve();base.mkdir(parents=True,exist_ok=True)
wheel=source/'dist/opencode_shunt-4.3.0-py3-none-any.whl';tarball=source/'npm/opencode-shunt-4.3.0.tgz'
with zipfile.ZipFile(wheel) as z:
 for path in (source/'src/opencode_shunt').rglob('*'):
  if path.is_file() and path.suffix in ('.py','.ts','.json','.md','.mjs'):
   assert z.read(str(path.relative_to(source/'src')))==path.read_bytes(),str(path)
def run(argv,**kw):
 r=subprocess.run([str(x) for x in argv],capture_output=True,text=True,timeout=180,**kw)
 if r.returncode:raise RuntimeError(' '.join(map(str,argv[:3]))+'\n'+r.stdout[-2000:]+'\n'+r.stderr[-2000:])
 return r.stdout
run([sys.executable,'-m','venv',base/'venv'])
python=base/'venv/bin/python';cli=base/'venv/bin/shunt'
run([python,'-m','pip','install','--no-index','--no-deps',pathlib.Path(args.previous_wheel).resolve()])
upgrade=base/'upgrade';upgrade.mkdir(exist_ok=True)
run([cli,'init',upgrade]);run([cli,'config',upgrade,'--orchestrator','openai/gpt-6.2-sol#high','--light','openai/gpt-6-luna#low','--yes'])
prior={n:(upgrade/'.opencode'/n).read_bytes() for n in ('shunt.json','shunt.local.json')}
run([python,'-m','pip','install','--no-index','--no-deps',wheel]);run([cli,'update',upgrade]);run([cli,'update',upgrade])
assert all((upgrade/'.opencode'/n).read_bytes()==v for n,v in prior.items())
assert 'workflow' not in json.loads(prior['shunt.json'])
fresh=base/'fresh';fresh.mkdir(exist_ok=True)
# No model calls: actual host catalog, explicit assignments, real dependency install.
env={**os.environ,'npm_config_cache':str(base/'npm-cache')}
run([cli,'setup',fresh,'--manual','--strong','openai/gpt-6.2-sol#high','--executor','openai/gpt-6-luna#low','--reviewer','openai/gpt-6-luna#low','--profile','balanced','--verify-command','python3 test_app.py','--yes'],env=env)
(fresh/'test_app.py').write_text('assert True\n')
(fresh/'app.txt').write_text('one\ntwo\n')
for arguments in (['--version'],['modes',fresh],['roles',fresh],['doctor',fresh,'--models'],['exact',fresh,'--action','count','--path','app.txt'],['uninstall',fresh,'--check']):
 output=run([cli,*arguments],env=env)
 if arguments[0]=='doctor':(base/'doctor.txt').write_text(output)
# Registry audit for the actual installed runtime dependency graph.
audit=subprocess.run(['npm','audit','--json'],cwd=fresh/'.opencode',env=env,capture_output=True,text=True,timeout=90)
audit_data=json.loads(audit.stdout);(base/'dependency-audit.json').write_text(json.dumps(audit_data,indent=2))
assert audit.returncode==0,audit_data.get('metadata')
run(['npm','install','--prefix',base/'npm','--ignore-scripts','--no-audit','--no-fund',tarball],env=env)
launcher=base/'npm/node_modules/.bin/shunt';launcher_env={**env,'XDG_CACHE_HOME':str(base/'launcher-cache')}
assert '4.3.0' in run([launcher,'--version'],env=launcher_env)
run([launcher,'modes',fresh],env=launcher_env)
run([cli,'uninstall',fresh]);assert not (fresh/'.opencode/plugins/shunt/index.ts').exists()
report={'wheel_source_audit':True,'wheel_upgrade_421':True,'configuration_preserved':True,'legacy_policy_preserved':True,
 'fresh_setup_actual_catalog':True,'runtime_dependencies_installed':True,'doctor_models':True,'exact_without_inference':True,
 'npm_fresh':True,'uninstall':True,'dependency_vulnerabilities':audit_data['metadata']['vulnerabilities'],
 'wheel_sha256':hashlib.sha256(wheel.read_bytes()).hexdigest(),'npm_sha256':hashlib.sha256(tarball.read_bytes()).hexdigest()}
(base/'result.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
