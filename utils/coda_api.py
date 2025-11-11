import io
import logging
import os
import time
import zipfile

import requests
from dotenv import load_dotenv

from utils.retry import retry

load_dotenv()
logger = logging.getLogger('extract_from_coda')

class CodaAPI:
    def __init__(self, api_token=None):
        self.api_token = api_token or os.getenv('CODA_API_TOKEN')
        if not self.api_token:
            raise ValueError('Coda API token is required')
        self.base_url = 'https://coda.io/apis/v1'
        self.headers = {
            'Authorization': f'Bearer {self.api_token}',
            'Content-Type': 'application/json'
        }
        self.rate_limit_remaining = 100
        self.rate_limit_reset = 0

    def _handle_rate_limit(self):
        if self.rate_limit_remaining <= 1:
            wait_time = max(0, self.rate_limit_reset - time.time())
            if wait_time > 0:
                logger.warning(f'Rate limit reached. Waiting {wait_time:.2f} seconds...')
                time.sleep(wait_time + 1)

    @retry(
        max_tries=5,
        delay_seconds=2,
        backoff_factor=2,
        exceptions=(requests.exceptions.RequestException,)
    )
    def _make_request(self, method, endpoint, params=None, data=None):
        self._handle_rate_limit()
        if endpoint.startswith('http://') or endpoint.startswith('https://'):
            url = endpoint
        else:
            url = f'{self.base_url}/{endpoint}'
        response = requests.request(
            method,
            url,
            headers=self.headers,
            params=params,
            json=data
        )
        self.rate_limit_remaining = int(response.headers.get('X-RateLimit-Remaining', 100))
        self.rate_limit_reset = int(response.headers.get('X-RateLimit-Reset', 0))
        if response.status_code == 429:
            wait_time = float(response.headers.get('Retry-After', 60))
            raise requests.exceptions.RequestException(
                f'Rate limit exceeded. Retry after {wait_time} seconds.'
            )
        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code
            error_message = str(e)
            try:
                error_json = e.response.json()
                if 'error' in error_json:
                    error_message = error_json['error']
            except ValueError:
                pass
            if status_code == 401:
                raise requests.exceptions.RequestException(f'Authentication error: {error_message}')
            elif status_code == 403:
                raise requests.exceptions.RequestException(f'Permission denied: {error_message}')
            elif status_code == 404:
                raise requests.exceptions.RequestException(f'Resource not found: {error_message}')
            elif status_code == 429:
                wait_time = float(e.response.headers.get('Retry-After', 60))
                raise requests.exceptions.RequestException(
                    f'Rate limit exceeded. Retry after {wait_time} seconds.'
                )
            else:
                raise requests.exceptions.RequestException(f'API error ({status_code}): {error_message}')
        return response.json()

    def _paginate_items(self, endpoint, params=None, limit=100):
        all_items = []
        page_token = None
        while True:
            request_params = dict(params or {})
            if page_token:
                request_params['pageToken'] = page_token
                request_params.pop('limit', None)
            else:
                request_params.setdefault('limit', limit)
            response = self._make_request('GET', endpoint, params=request_params)
            items = response.get('items', [])
            all_items.extend(items)
            page_token = response.get('nextPageToken')
            if not page_token:
                break
        return all_items

    def list_docs(self):
        items = self._paginate_items('docs')
        return {'items': items}

    def get_doc(self, doc_id):
        return self._make_request('GET', f'docs/{doc_id}')

    def list_pages(self, doc_id):
        items = self._paginate_items(f'docs/{doc_id}/pages')
        return {'items': items}

    def list_tables(self, doc_id):
        items = self._paginate_items(f'docs/{doc_id}/tables')
        return {'items': items}

    def get_table(self, doc_id, table_id):
        return self._make_request('GET', f'docs/{doc_id}/tables/{table_id}')

    def get_table_rows(self, doc_id, table_id):
        endpoint = f'docs/{doc_id}/tables/{table_id}/rows'
        items = []
        page_token = None
        while True:
            params = {'limit': 100}
            if page_token:
                params['pageToken'] = page_token
                params.pop('limit', None)
            response = self._make_request('GET', endpoint, params=params)
            items.extend(response.get('items', []))
            page_token = response.get('nextPageToken')
            if not page_token:
                break
        return {'items': items}

    def _download_file(self, url):
        response = requests.get(url)
        if response.status_code == 403:
            response = requests.get(url, headers=self.headers)
        response.raise_for_status()
        return response.content

    def _extract_export_payload(self, content_bytes, output_format):
        if content_bytes.startswith(b'PK'):
            ext = {
                'markdown': '.md',
                'html': '.html'
            }.get(output_format.lower(), f'.{output_format.lower()}')
            with zipfile.ZipFile(io.BytesIO(content_bytes)) as zipped:
                file_entries = [name for name in zipped.namelist() if not name.endswith('/')]
                if not file_entries:
                    raise RuntimeError('Export archive is empty')
                candidates = [name for name in file_entries if name.lower().endswith(ext)]
                target_name = candidates[0] if candidates else file_entries[0]
                return zipped.read(target_name).decode('utf-8')
        return content_bytes.decode('utf-8')

    def export_page_content(self, doc_id, page_id, output_format='markdown', poll_interval=2, max_attempts=15):
        """Export page content as markdown or html using the Coda API export workflow."""
        endpoint = f'docs/{doc_id}/pages/{page_id}/export'
        data = {'outputFormat': output_format}
        export_job = self._make_request('POST', endpoint, data=data)
        export_href = export_job.get('href')
        if not export_href:
            raise RuntimeError(f'Export initiation failed for page {page_id} in doc {doc_id}')
        for attempt in range(max_attempts):
            status_response = self._make_request('GET', export_href)
            status = status_response.get('status')
            if status in ('pending', 'running', 'inProgress'):
                time.sleep(poll_interval)
                continue
            if status == 'complete' and status_response.get('downloadLink'):
                content_bytes = self._download_file(status_response['downloadLink'])
                return self._extract_export_payload(content_bytes, output_format)
            if status == 'failed':
                raise RuntimeError(f'Export failed for page {page_id} in doc {doc_id}: {status_response}')
            time.sleep(poll_interval)
        raise RuntimeError(f'Export for page {page_id} in doc {doc_id} did not complete in time')

    def export_doc_content(self, doc_id, output_format='markdown', poll_interval=2, max_attempts=15):
        """Export entire doc content (used as fallback when page-level export is unavailable)."""
        endpoint = f'docs/{doc_id}/content'
        data = {'outputFormat': output_format}
        export_job = self._make_request('POST', endpoint, data=data)
        export_href = export_job.get('href')
        if not export_href:
            raise RuntimeError(f'Export initiation failed for doc {doc_id}')
        for _ in range(max_attempts):
            status_response = self._make_request('GET', export_href)
            status = status_response.get('status')
            if status in ('pending', 'running', 'inProgress'):
                time.sleep(poll_interval)
                continue
            if status == 'complete' and status_response.get('downloadLink'):
                content_bytes = self._download_file(status_response['downloadLink'])
                return self._extract_export_payload(content_bytes, output_format)
            if status == 'failed':
                raise RuntimeError(f'Doc export failed for doc {doc_id}: {status_response}')
            time.sleep(poll_interval)
        raise RuntimeError(f'Doc export for {doc_id} did not complete in time')
