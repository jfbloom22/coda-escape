import sys
import argparse
import subprocess
from pathlib import Path

from utils.logging_config import configure_logger

logger = configure_logger('coda_to_outline')

def run_extract(doc_ids=None, output_dir='./data/raw'):
    cmd = [sys.executable, 'extract_from_coda.py', '--output-dir', output_dir]
    if doc_ids:
        cmd.extend(['--doc-ids'] + doc_ids)
    logger.info(f'Running extraction: {" ".join(cmd)}')
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f'Extraction failed: {result.stderr}')
        return False
    logger.info(f'Extraction output: {result.stdout}')
    return True

def run_upload(input_dir='./data/raw', collection_id=None, publish=False, dry_run=False, replace_collection=False):
    cmd = [sys.executable, 'upload_to_outline.py', '--input-dir', input_dir]
    if collection_id:
        cmd.extend(['--collection-id', collection_id])
    if publish:
        cmd.append('--publish')
    if dry_run:
        cmd.append('--dry-run')
    if replace_collection:
        cmd.append('--replace-collection')
    logger.info(f'Running upload: {" ".join(cmd)}')
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f'Upload failed: {result.stderr}')
        return False
    logger.info(f'Upload output: {result.stdout}')
    return True

def main():
    parser = argparse.ArgumentParser(description='Coda to Outline ETL Pipeline')
    parser.add_argument('--doc-ids', nargs='+', help='Specific Coda doc IDs to process')
    parser.add_argument('--collection-id', help='Target Outline collection ID')
    parser.add_argument('--publish', action='store_true', help='Publish documents immediately')
    parser.add_argument('--dry-run', action='store_true', help='Dry run (no actual uploads)')
    parser.add_argument('--replace-collection', action='store_true', help='Delete existing docs in the target collection before uploading')
    parser.add_argument('--skip-extract', action='store_true', help='Skip extraction step')
    parser.add_argument('--skip-upload', action='store_true', help='Skip upload step')
    args = parser.parse_args()
    try:
        Path('./data/raw').mkdir(parents=True, exist_ok=True)
        if not args.skip_extract:
            logger.info('Starting extraction phase')
            if not run_extract(args.doc_ids):
                logger.error('Extraction phase failed')
                return 1
            logger.info('Extraction phase completed')
        else:
            logger.info('Skipping extraction phase')
        if not args.skip_upload:
            logger.info('Starting upload phase')
            if not run_upload(collection_id=args.collection_id, publish=args.publish, dry_run=args.dry_run, replace_collection=args.replace_collection):
                logger.error('Upload phase failed')
                return 1
            logger.info('Upload phase completed')
        else:
            logger.info('Skipping upload phase')
        logger.info('Pipeline completed successfully')
    except Exception as e:
        logger.error(f'Pipeline error: {str(e)}')
        return 1
    return 0

if __name__ == '__main__':
    exit(main()) 
