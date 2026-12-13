"""Remove only manifest-owned, unchanged runtime files; keep user data and config."""
import hashlib
import json
from . import paths, installer, registration


def run(repo, *, check=False):
    directory=repo/'.opencode'
    try:
        manifest=installer.read_manifest(directory)
        if not manifest.get('files'):raise ValueError('No installation manifest; nothing removed.')
        target=directory/'opencode.json'
        if not target.exists():target=directory/'opencode.jsonc'
        original=target.read_text() if target.exists() else '{}'
        clean=registration.clean_jsonc(original)
        data=json.loads(clean)
        entries=data.get('plugins',[])
        kept=[e for e in entries if (e if isinstance(e,str) else e.get('package') if isinstance(e,dict) else None)!='./plugins/shunt']
        replacement=original
        if len(kept)!=len(entries):
            decoder=json.JSONDecoder();position=clean.index('{')+1
            while position<len(clean):
                while clean[position].isspace() or clean[position]==',':position+=1
                key,end=decoder.raw_decode(clean,position);position=end
                while clean[position].isspace() or clean[position]==':':position+=1
                _,end=decoder.raw_decode(clean,position)
                if key=='plugins':
                    replacement=original[:position]+json.dumps(kept)+original[end:];break
                position=end
        remove=[];preserved=[]
        for name,digest in manifest['files'].items():
            path=directory/name
            if not path.resolve().is_relative_to(directory.resolve()) or path.is_symlink():continue
            if not path.is_file() or name in installer.CONFIG_FILES:continue
            if hashlib.sha256(path.read_bytes()).hexdigest()==digest:remove.append(path)
            else:preserved.append(name)
        print(f'Unregister Shunt; remove {len(remove)} unchanged runtime files; preserve configuration, reports, dependencies and {len(preserved)} edited files.')
        if check:return 0
        if replacement!=original:
            backup=target.with_name(target.name+'.before-shunt-uninstall.bak')
            if backup.exists():backup=target.with_name(backup.name+'.'+hashlib.sha256(original.encode()).hexdigest()[:12])
            backup.write_text(original);backup.chmod(0o600)
            target.write_text(replacement)
        for name in preserved:
            if name.startswith('plugins/'):
                path=directory/name
                backup=directory/'shunt-uninstalled-backup'/name
                backup.parent.mkdir(parents=True,exist_ok=True)
                if backup.exists():backup=backup.with_name(backup.name+'.'+hashlib.sha256(path.read_bytes()).hexdigest()[:12])
                path.replace(backup)
        for path in remove:path.unlink()
        (directory/paths.MANIFEST_NAME).unlink(missing_ok=True)
        return 0
    except (ValueError,OSError,TypeError) as error:
        print(f'Uninstall stopped: {error}');return 1
