import json
from typing import Callable
import pandas as pd
from ..data import DataValidationError
from ..sources import DataStore, _http_get
from .base import Capabilities, ConnectorResult

def _conferir(data: bytes) -> None:
    payload = json.loads(data.decode('utf-8'))
    if not isinstance(payload, list) or not payload or not all('data' in i and 'valor' in i for i in payload):
        raise ValueError('resposta SGS sem dados')


class BcbSgsConnector:
    '''Conector SGS via JSON legado; revalidar com OData oficial antes de 15/01/2027.'''
    institution = 'Banco Central do Brasil'
    capabilities = Capabilities('bcb', ('code', 'start', 'end'), ('name', 'unit'), 'date, value')
    documentation_url = 'https://www3.bcb.gov.br/sgspub/rest/odata-docs'
    endpoint = 'https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados'
    def __init__(self, store: DataStore, http_get: Callable = _http_get): self.store, self.http_get = store, http_get
    def fetch(self, *, code: int, start: str, end: str, name: str = 'Série SGS', unit: str = '') -> ConnectorResult:
        if not isinstance(code, int) or code <= 0: raise DataValidationError('O código SGS deve ser inteiro positivo.')
        url = f'{self.endpoint.format(code=code)}?formato=json&dataInicial={start}&dataFinal={end}'
        params = {'code': code, 'start': start, 'end': end}
        cached = self.store.get(f'bcb_sgs_{code}', url=url, params=params, fetcher=lambda: self.http_get(url, 90), validar=_conferir)
        try: payload = json.loads(cached.path.read_text(encoding='utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc: raise DataValidationError('Resposta SGS não é JSON válido.') from exc
        if not isinstance(payload, list) or not payload: raise DataValidationError('Série SGS vazia ou inválida.')
        rows = []
        for item in payload:
            try:
                date = pd.to_datetime(item['data'], dayfirst=True, errors='raise')
                raw = str(item['valor'])
                value = float(raw.replace('.', '').replace(',', '.')) if ',' in raw else float(raw)
            except (KeyError, TypeError, ValueError) as exc: raise DataValidationError(f'Registro SGS inválido: {item!r}') from exc
            rows.append({'date': date, 'value': value})
        frame = pd.DataFrame(rows).sort_values('date').reset_index(drop=True)
        if frame.date.duplicated().any(): raise DataValidationError('Série SGS contém datas duplicadas.')
        meta = {'dataset_id': f'bcb_sgs_{code}', 'institution': self.institution, 'name': name, 'unit': unit,
                'source_url': url, 'parameters': params, 'file_sha256': cached.sha256,
                'file_size_bytes': cached.size_bytes, 'acquisition_date_utc': cached.acquired_at_utc,
                'served_from_cache': cached.from_cache, 'live_status': 'consulta não conferida individualmente'}
        return ConnectorResult(meta['dataset_id'], self.institution, url, params, frame, meta)
