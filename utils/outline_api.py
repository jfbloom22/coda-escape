import os
import time
import logging

import requests
from dotenv import load_dotenv

from utils.retry import retry

load_dotenv()

class OutlineAPI:
    def __init__(self, api_token=None, api_url=None):
        self.api_token = api_token or os.getenv('OUTLINE_API_TOKEN')
        self.api_url = api_url or os.getenv('OUTLINE_API_URL')
        if not self.api_token:
            raise ValueError('Outline API token is required')
        if not self.api_url:
            raise ValueError('Outline API URL is required')
        self.api_url = self.api_url.rstrip('/')
        self.headers = {
            'Authorization': f'Bearer {self.api_token}',
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }

    @retry(
        max_tries=3,
        delay_seconds=1,
        backoff_factor=2,
        exceptions=(requests.exceptions.RequestException,)
    )
    def _make_request(self, method, endpoint, params=None, data=None):
        url = f"{self.api_url}/{endpoint.lstrip('/')}"
        while True:
            response = requests.request(
                method,
                url,
                headers=self.headers,
                params=params,
                json=data
            )
            if response.status_code == 429:
                wait_time = float(response.headers.get('Retry-After', 60))
                logging.getLogger('upload_to_outline').warning(
                    f'Outline rate limit hit. Sleeping {wait_time:.2f} seconds before retrying {endpoint}.'
                )
                time.sleep(wait_time)
                continue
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
                    logging.getLogger('upload_to_outline').warning(
                        f'Outline rate limit hit. Sleeping {wait_time:.2f} seconds before retrying {endpoint}.'
                    )
                    time.sleep(wait_time)
                    continue
                else:
                    raise requests.exceptions.RequestException(f'API error ({status_code}): {error_message}')
            return response.json()

    def get_collections(self, limit=100, offset=0):
        payload = {'limit': limit, 'offset': offset}
        return self._make_request('POST', 'collections.list', data=payload)

    def get_collection(self, collection_id):
        return self._make_request('POST', 'collections.info', data={'id': collection_id})

    def list_documents(self, collection_id, limit=100, offset=0):
        payload = {
            'collectionId': collection_id,
            'limit': limit,
            'offset': offset
        }
        return self._make_request('POST', 'documents.list', data=payload)

    def list_drafts(self, limit=100, offset=0):
        payload = {'limit': limit, 'offset': offset}
        return self._make_request('POST', 'documents.drafts', data=payload)

    def create_document(self, title, text, collection_id, publish=False, parent_document_id=None):
        data = {
            'title': title,
            'text': text,
            'collectionId': collection_id,
            'publish': publish
        }
        if parent_document_id:
            data['parentDocumentId'] = parent_document_id
        response = self._make_request('POST', 'documents.create', data=data)
        return response.get('data', response)

    def get_document(self, document_id):
        response = self._make_request('POST', 'documents.info', data={'id': document_id})
        return response.get('data', response)

    def delete_document(self, document_id):
        return self._make_request('POST', 'documents.delete', data={'id': document_id})
