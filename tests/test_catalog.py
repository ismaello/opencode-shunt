import json
from dataclasses import asdict
import pytest
from opencode_shunt import catalog


def raw(mid='small', provider='cloud', **kwargs):
    return {'id':mid,'providerID':provider,'name':mid,'enabled':True,'status':'active',
        'capabilities':{'tools':True,'input':['text'],'output':['text']},
        'limit':{'context':32768},'cost':[],'variants':[],**kwargs}


def test_catalog_filters_capabilities_disabled_and_layered_policy():
    models=[raw(),raw('disabled',enabled=False),raw('notools',capabilities={'tools':False}),
            raw('retired',status='deprecated'),raw('blocked','other'),raw('image',capabilities={'tools':True,'input':['text'],'output':['image']})]
    providers=[{'id':'cloud'},{'id':'other'}]
    docs=[{'info':{'policies':[{'action':'provider.use','resource':'*','effect':'deny'}, {'action':'provider.use','resource':'cloud','effect':'allow'}]}}]
    assert [m.ref for m in catalog.normalize(models,providers,docs)]==['cloud/small']
    assert catalog.normalize(models,providers,docs,[])==[]
    # A project's allow cannot relax a denial in another configuration source.
    docs.append({'info':{'policies':[{'action':'provider.use','resource':'cloud','effect':'deny'}]}})
    assert catalog.normalize(models,providers,docs)==[]


def test_local_is_endpoint_not_provider_name_and_zero_price_unknown():
    models=[raw(provider='ollama',cost=[{'input':0,'output':0}]),raw(provider='custom')]
    providers=[{'id':'ollama','settings':{'baseURL':'https://remote.example/v1'}}, {'id':'custom','settings':{'baseURL':'http://[::1]:8000/v1','apiKey':'SECRET'}}]
    result=catalog.normalize(models,providers,[])
    by={m.provider:m for m in result}
    assert not by['ollama'].local and by['custom'].local
    assert by['ollama'].input_price is None
    assert 'SECRET' not in json.dumps([asdict(m) for m in result])


def test_variants_exist_and_no_secret_headers_are_exported():
    model=raw(variants=[{'id':'quick','settings':{'reasoningEffort':'none'},'headers':{'Authorization':'SECRET'}}, {'id':'deep'}])
    result=catalog.normalize([model],[{'id':'cloud'}],[])
    assert [m.ref for m in result]==['cloud/small','cloud/small#deep','cloud/small#quick']
    assert next(m for m in result if m.ref.endswith('#quick')).fast_variant
    assert 'SECRET' not in str([asdict(m) for m in result])


def test_suggestion_is_deterministic_and_explains_unknown_prices():
    models=[catalog.Model('cloud/strong','Strong',False,32768),
            catalog.Model('cloud/mini','Mini',False,32768,economy_hint=True),
            catalog.Model('custom/local#quick','Local',True,32768,fast_variant=True)]
    p=catalog.suggest(models,'cloud/strong')
    assert (p['planner'],p['executor'],p['reviewer'])==('cloud/strong','custom/local#quick','cloud/mini')
    assert 'unverified' in p['reasons']['reviewer']
    assert catalog.suggest(models,'cloud/strong','speed')['executor']=='cloud/mini'
    assert catalog.suggest(models[:1],'cloud/strong')['reviewer']=='cloud/strong'
    with pytest.raises(ValueError,match='not available'):
        catalog.suggest(models,'cloud/nonexistent')


def test_policy_glob_does_not_interpret_character_classes():
    assert catalog.allowed_by_documents('abc',[{'info':{'policies':[{'action':'provider.use','resource':'[abc]','effect':'deny'}]}}])
