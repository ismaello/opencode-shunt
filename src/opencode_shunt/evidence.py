"""A model finding is not authority to change acceptance criteria or execute code."""
from __future__ import annotations
import hashlib
import json


def parse(answer):
    text=answer.strip()
    if text.startswith('```'):
        lines=text.splitlines()
        if lines[-1].strip()!='```':raise ValueError('Incomplete reviewer JSON')
        text='\n'.join(lines[1:-1])
    try:value=json.loads(text)
    except ValueError:raise ValueError('Invalid reviewer JSON') from None
    if not isinstance(value,dict) or value.get('verdict') not in ('pass','repair'):
        raise ValueError('Reviewer must return pass or repair')
    issues,checked=value.get('issues'),value.get('checked')
    if not isinstance(issues,list) or len(issues)>20 or not isinstance(checked,list) or not checked:
        raise ValueError('Reviewer must provide structured evidence')
    if not all(isinstance(s,str) and s.strip() and len(s)<=2000 for s in checked):
        raise ValueError('Invalid review evidence')
    if (value['verdict']=='pass') != (not issues):raise ValueError('Contradictory review')
    for issue in issues:
        if not isinstance(issue,dict) or not all(isinstance(issue.get(k),str) and issue[k].strip()
                and len(issue[k])<=4000 for k in ('file','problem','evidence')):
            raise ValueError('Review issues need file, problem and evidence')
        if issue.get('severity','important') not in ('suggestion','important','critical'):
            raise ValueError('Invalid finding severity')
        if 'check' in issue and not isinstance(issue['check'],str):raise ValueError('Invalid check identifier')
    return value


def findings(review, repo, trusted_checks):
    found=[]
    for issue in review['issues']:
        target=(repo/issue['file']).resolve()
        inside=target.is_relative_to(repo.resolve()) and target.is_file()
        digest=hashlib.sha256(target.read_bytes()).hexdigest() if inside else 'unavailable'
        identity=json.dumps([issue['file'],issue['problem'],digest],ensure_ascii=False)
        check=issue.get('check')
        found.append({**issue,'id':hashlib.sha256(identity.encode()).hexdigest()[:20],
                      'severity':issue.get('severity','important'),
                      'state':'suggestion' if issue.get('severity')=='suggestion' else 'unconfirmed',
                      'check':check if check in trusted_checks else None,
                      'source_hash':digest})
    return found
