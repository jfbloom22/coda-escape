import os
import json
import argparse
import logging
from pathlib import Path
from typing import Dict, List, Optional

from utils.outline_api import OutlineAPI
from utils.logging_config import configure_logger

logger = configure_logger('upload_to_outline')
DEFAULT_COLLECTION_ID = os.getenv('OUTLINE_COLLECTION_ID') or 'from-coda-p63NwZRvn2'


def load_manifest_entries(input_path: Path) -> List[Dict]:
    entries: List[Dict] = []
    for manifest_path in sorted(input_path.glob('*_pages_manifest.json')):
        try:
            with open(manifest_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    entries.extend(data.get('pages', []))
                elif isinstance(data, list):
                    entries.extend(data)
        except Exception as exc:
            logger.error(f'Failed to read manifest {manifest_path}: {exc}')
    return entries


def compute_depths(entries: List[Dict]) -> Dict[str, Optional[str]]:
    parent_lookup = {entry.get('page_id'): entry.get('parent_page_id') for entry in entries}
    depth_cache: Dict[str, int] = {}

    def depth_for(page_id: Optional[str]) -> int:
        if not page_id:
            return 0
        if page_id in depth_cache:
            return depth_cache[page_id]
        parent_id = parent_lookup.get(page_id)
        if not parent_id:
            depth_cache[page_id] = 0
        else:
            depth_cache[page_id] = depth_for(parent_id) + 1
        return depth_cache[page_id]

    for entry in entries:
        pid = entry.get('page_id')
        entry['depth'] = depth_for(pid)
    return parent_lookup


def build_upload_plan(input_path: Path) -> List[Dict]:
    manifest_entries = load_manifest_entries(input_path)
    if manifest_entries:
        filtered_entries: List[Dict] = []
        for entry in manifest_entries:
            file_name = entry.get('file_name')
            if not file_name:
                continue
            file_path = input_path / file_name
            if not file_path.exists():
                logger.warning(f'Manifest references missing file: {file_name}')
                continue
            entry['file_path'] = file_path
            filtered_entries.append(entry)
        if filtered_entries:
            compute_depths(filtered_entries)
            filtered_entries.sort(key=lambda e: (e.get('depth', 0), e.get('order') or 0, e.get('page_name') or ''))
            return filtered_entries
        logger.warning('Manifest files found but none of the referenced Markdown files exist. Falling back to file globbing.')
    plan: List[Dict] = []
    for file_path in sorted(input_path.glob('*.md')):
        plan.append({
            'file_path': file_path,
            'page_name': None,
            'parent_page_id': None,
            'page_id': None,
            'depth': 0,
            'order': None,
            'file_name': file_path.name
        })
    return plan

def resolve_collection(outline_api, collection_identifier):
    response = outline_api.get_collection(collection_identifier)
    collection_data = response.get('data', {})
    resolved_id = collection_data.get('id')
    if not resolved_id:
        raise ValueError(f'Collection {collection_identifier} not found or missing id in response')
    name = collection_data.get('name', 'Unknown')
    logger.info(f'Target collection: {name} ({resolved_id})')
    return resolved_id, name


def list_collection_document_ids(outline_api, collection_id):
    document_ids: List[str] = []
    offset = 0
    while True:
        response = outline_api.list_documents(collection_id, limit=100, offset=offset)
        docs = response.get('data', [])
        if not docs:
            break
        document_ids.extend(doc.get('id') for doc in docs if doc.get('id'))
        if len(docs) < 100:
            break
        offset += len(docs)
    return document_ids


def list_collection_draft_ids(outline_api, collection_id):
    draft_ids: List[str] = []
    offset = 0
    while True:
        response = outline_api.list_drafts(limit=100, offset=offset)
        drafts = response.get('data', [])
        if not drafts:
            break
        for draft in drafts:
            if draft.get('collectionId') == collection_id and draft.get('id'):
                draft_ids.append(draft['id'])
        if len(drafts) < 100:
            break
        offset += len(drafts)
    return draft_ids


def purge_collection(outline_api, collection_id, dry_run=False):
    logger.info('Replace requested: deleting existing documents in the target collection')
    published_ids = list_collection_document_ids(outline_api, collection_id)
    draft_ids = list_collection_draft_ids(outline_api, collection_id)
    if not published_ids and not draft_ids:
        logger.info('No existing documents found in collection; nothing to delete')
        return
    if published_ids:
        logger.info(f'{"[DRY RUN] Would delete" if dry_run else "Deleting"} {len(published_ids)} published documents')
        for doc_id in published_ids:
            if dry_run:
                logger.info(f'[DRY RUN] Would delete published doc {doc_id}')
            else:
                outline_api.delete_document(doc_id)
    if draft_ids:
        logger.info(f'{"[DRY RUN] Would delete" if dry_run else "Deleting"} {len(draft_ids)} draft documents')
        for doc_id in draft_ids:
            if dry_run:
                logger.info(f'[DRY RUN] Would delete draft doc {doc_id}')
            else:
                outline_api.delete_document(doc_id)

def upload_files(outline_api, input_dir='./data/raw', collection_id=None, publish=False, dry_run=False, replace_collection=False):
    logger.info('Upload phase started')
    input_path = Path(input_dir)
    plan = build_upload_plan(input_path)
    logger.info(f'Found {len(plan)} files to upload')
    resolved_collection_id = collection_id
    if collection_id:
        resolved_collection_id, _ = resolve_collection(outline_api, collection_id)
    if replace_collection and resolved_collection_id:
        purge_collection(outline_api, resolved_collection_id, dry_run=dry_run)
    uploaded = 0
    errors = 0
    outline_parent_map: Dict[str, str] = {}
    for entry in plan:
        file_path = entry['file_path']
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            page_name = entry.get('page_name')
            title = page_name or file_path.stem
            stripped_content = content
            if stripped_content.startswith('# '):
                stripped_content = '\n'.join(stripped_content.split('\n')[1:]).strip()
            parent_outline_id = None
            parent_page_id = entry.get('parent_page_id')
            if parent_page_id:
                parent_outline_id = outline_parent_map.get(parent_page_id)
                if not parent_outline_id:
                    logger.warning(f'Parent page {parent_page_id} for {title} missing; uploading at root level.')
            logger.info(f'Uploading: {title}')
            if dry_run:
                logger.info(f'[DRY RUN] Would upload {title} to collection {resolved_collection_id} parent {parent_outline_id}')
                if entry.get('page_id'):
                    outline_parent_map[entry['page_id']] = f'dry-run-{entry["page_id"]}'
                uploaded += 1
                continue
            response = outline_api.create_document(
                title,
                stripped_content,
                resolved_collection_id,
                publish,
                parent_outline_id
            )
            doc_id = response.get('id', 'unknown')
            logger.info(f'Uploaded document: {title} (ID: {doc_id})')
            if entry.get('page_id') and doc_id != 'unknown':
                outline_parent_map[entry['page_id']] = doc_id
            uploaded += 1
        except Exception as e:
            logger.exception(f'Error uploading {file_path.name} (title: {title}): {str(e)}')
            errors += 1
    logger.info(f'Upload phase completed: {uploaded} documents uploaded, {errors} errors')
    return uploaded, errors

def main():
    parser = argparse.ArgumentParser(description='Upload Markdown files to Outline')
    parser.add_argument('--input-dir', default='./data/raw', help='Input directory with Markdown files')
    parser.add_argument('--collection-id', default=DEFAULT_COLLECTION_ID, help='Target Outline collection ID (defaults to OUTLINE_COLLECTION_ID env or From Coda collection)')
    parser.add_argument('--publish', action='store_true', help='Publish documents immediately')
    parser.add_argument('--dry-run', action='store_true', help='Dry run (no actual uploads)')
    parser.add_argument('--replace-collection', action='store_true', help='Delete existing docs in the target collection before uploading')
    args = parser.parse_args()
    try:
        outline_api = OutlineAPI()
        if not args.collection_id:
            raise ValueError('Collection ID is required. Provide --collection-id or set OUTLINE_COLLECTION_ID in your .env file.')
        uploaded, errors = upload_files(
            outline_api,
            args.input_dir,
            args.collection_id,
            args.publish,
            args.dry_run,
            args.replace_collection
        )
        logger.info(f'Upload complete. Successfully uploaded {uploaded} documents with {errors} errors.')
    except Exception as e:
        logger.error(f'Error: {str(e)}')
        return 1
    return 0

if __name__ == '__main__':
    exit(main()) 
