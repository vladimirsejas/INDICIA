import json
import pytest
from indicia.sources import DataStore
from indicia.connectors import BcbSgsConnector, SidraConnector
from indicia.data import DataValidationError

def test_sidra_connector_cache(tmp_path):
    payload=[{'NC':'Nível Territorial (Código)','D1C':'Município (Código)','D1N':'Município','D2C':'Variável (Código)','V':'Valor'},{'NC':'6','D1C':'3550308','D1N':'São Paulo','D2C':'93','V':'100'}]
    c=SidraConnector(DataStore(tmp_path)); result=c.fetch(table='4709',variable='93',period='2022',value_column='population')
    assert result.institution=='IBGE' and result.frame.iloc[0].population==100

def test_bcb_connector_cache_and_duplicate_validation(tmp_path):
    payload=[{'data':'01/01/2020','valor':'4,5'},{'data':'01/02/2020','valor':'4,6'}]; calls=[]
    def get(url,timeout): calls.append(url); return json.dumps(payload).encode()
    c=BcbSgsConnector(DataStore(tmp_path),get); result=c.fetch(code=4390,start='01/01/2020',end='31/12/2020')
    assert list(result.frame.value)==[4.5,4.6]
    c.fetch(code=4390,start='01/01/2020',end='31/12/2020'); assert len(calls)==1
    bad=BcbSgsConnector(DataStore(tmp_path/'bad'),lambda u,t: json.dumps(payload+[payload[0]]).encode())
    with pytest.raises(DataValidationError,match='duplicadas'): bad.fetch(code=4390,start='01/01/2020',end='31/12/2020')

def test_bcb_rejects_invalid_code(tmp_path):
    with pytest.raises(DataValidationError,match='positivo'): BcbSgsConnector(DataStore(tmp_path)).fetch(code=0,start='01/01/2020',end='31/12/2020')
