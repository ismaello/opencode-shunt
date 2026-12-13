import json
import time
import pytest
from opencode_shunt.budget import Budget


def budget(tmp_path,**changes):
    b=Budget(tmp_path/'budget.json',{'calls':0,'max_calls':2,'reserved_tokens':0,
        'reserved_cost_usd':0,'max_tokens':None,'max_cost_usd':None,
        'max_output_tokens':100,**changes},deadline=time.monotonic()+10)
    b.lease='phase';b.model='paid/mini'
    return b,{'lease':'phase','model':'paid/mini','input_bytes':20}


def test_worker_cannot_raise_or_refund_budget_by_editing_journal(tmp_path):
    b,request=budget(tmp_path)
    b.reserve(request)
    b.path.write_text('{"calls":0,"max_calls":999999}')
    b.reserve(request)
    with pytest.raises(ValueError,match='model_calls'):b.reserve(request)
    assert b.state['calls']==2 and json.loads(b.path.read_text())['max_calls']==2


def test_inactive_phase_and_other_model_rejected(tmp_path):
    b,request=budget(tmp_path)
    with pytest.raises(ValueError):b.reserve({**request,'model':'paid/strong'})
    b.deactivate()
    with pytest.raises(ValueError):b.reserve(request)
    assert b.state['calls']==0


def test_token_and_unknown_price_limits_stop_before_call(tmp_path):
    b,r=budget(tmp_path,max_tokens=119)
    with pytest.raises(ValueError,match='token_reservations'):b.reserve(r)
    b,r=budget(tmp_path,max_cost_usd=1)
    with pytest.raises(ValueError,match='price_coverage'):b.reserve(r)
    assert b.state['calls']==0


def test_deadline_is_owned_by_controller(tmp_path):
    b,r=budget(tmp_path);b.deadline=time.monotonic()-1
    with pytest.raises(ValueError,match='total_timeout'):b.reserve(r)
