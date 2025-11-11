import json
import argparse
import logging
from pathlib import Path
from markdownify import markdownify

from utils.coda_api import CodaAPI
from utils.logging_config import configure_logger

logger = configure_logger('extract_from_coda')

def setup_output_directory(output_dir):
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path

def build_parent_lookup(all_pages):
    parent_lookup = {page.get('id'): None for page in all_pages if page.get('id')}
    for page in all_pages:
        for child in page.get('children', []) or []:
            child_id = child.get('id')
            if child_id:
                parent_lookup[child_id] = page.get('id')
    return parent_lookup


def render_page_markdown(coda_api, doc_id, page_id):
    """Exports a page as HTML and converts it to Markdown so inline images are preserved."""
    html_content = None
    try:
        html_content = coda_api.export_page_content(doc_id, page_id, output_format='html')
    except Exception as exc:
        logger.warning(
            f'HTML export failed for page {page_id} in doc {doc_id} ({exc}). '
            'Falling back to doc-level export.'
        )
        html_content = coda_api.export_doc_content(doc_id, output_format='html')
    markdown_content = ''
    if html_content and '<' in html_content:
        markdown_content = markdownify(html_content, heading_style='ATX')
    if not markdown_content.strip():
        try:
            markdown_content = coda_api.export_page_content(doc_id, page_id, output_format='markdown')
        except Exception:
            markdown_content = coda_api.export_doc_content(doc_id, output_format='markdown')
    return markdown_content


def extract_docs(coda_api, doc_ids=None, page_ids=None, output_dir='./data/raw'):
    logger.info('Extraction phase started')
    output_path = setup_output_directory(output_dir)
    if not doc_ids:
        logger.info('No specific doc IDs provided. Fetching all accessible docs.')
        docs_response = coda_api.list_docs()
        doc_ids = [doc['id'] for doc in docs_response.get('items', [])]
    logger.info(f'Found {len(doc_ids)} docs to process')
    total_pages = 0
    total_tables = 0
    total_errors = 0
    for doc_idx, doc_id in enumerate(doc_ids, 1):
        try:
            logger.info(f'[{doc_idx}/{len(doc_ids)}] Processing doc: {doc_id}')
            doc = coda_api.get_doc(doc_id)
            doc_name = doc.get('name', 'Unnamed Doc')
            # Extract pages as markdown
            pages_response = coda_api.list_pages(doc_id)
            all_pages = pages_response.get('items', [])
            parent_lookup = build_parent_lookup(all_pages)
            page_order_lookup = {
                page.get('id'): index
                for index, page in enumerate(all_pages, start=1)
            }
            pages = all_pages
            logger.info(f'Found {len(pages)} pages in doc: {doc_name}')
            if page_ids:
                pages = [page for page in pages if page.get('id') in page_ids]
            for page_idx, page in enumerate(pages, 1):
                page_id = page.get('id')
                page_name = page.get('name', 'Unnamed Page')
                try:
                    logger.info(f'  [{page_idx}/{len(pages)}] Exporting markdown for page: {page_name} ({page_id})')
                    logger.debug(f'  Sending export request for page: {page_id}')
                    markdown_content = render_page_markdown(coda_api, doc_id, page_id)
                    if page_name and markdown_content and not markdown_content.lstrip().startswith('#'):
                        markdown_content = f'# {page_name}\n\n{markdown_content}'.strip()
                except Exception as e:
                    browser_link = page.get('browserLink', '')
                    logger.warning(
                        f'  Unable to export page {page_name} ({page_id}) in doc {doc_name} ({doc_id}): {str(e)}. '
                        'Creating placeholder with a link to the original page.'
                    )
                    placeholder_lines = [f'# {page_name}', '']
                    placeholder_lines.append('> This page is an embedded resource that cannot be exported via the Coda API.')
                    if browser_link:
                        placeholder_lines.append('')
                        placeholder_lines.append(f'[Open in Coda]({browser_link})')
                    markdown_content = '\n'.join(placeholder_lines)
                    total_errors += 1
                filename = f"{doc_id}_{page_id}.md"
                file_path = output_path / filename
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(markdown_content)
                logger.info(f'  Saved page markdown to {file_path}')
                total_pages += 1
            manifest_entries = []
            for page in pages:
                page_id = page.get('id')
                if not page_id:
                    continue
                manifest_entries.append({
                    'doc_id': doc_id,
                    'doc_name': doc_name,
                    'page_id': page_id,
                    'page_name': page.get('name', 'Unnamed Page'),
                    'parent_page_id': parent_lookup.get(page_id),
                    'order': page_order_lookup.get(page_id),
                    'file_name': f"{doc_id}_{page_id}.md"
                })
            manifest_path = output_path / f'{doc_id}_pages_manifest.json'
            with open(manifest_path, 'w', encoding='utf-8') as manifest_file:
                json.dump(manifest_entries, manifest_file, ensure_ascii=False, indent=2)
            logger.info(f'Saved page manifest to {manifest_path}')
            # Extract tables and rows
            tables_response = coda_api.list_tables(doc_id)
            tables = tables_response.get('items', [])
            logger.info(f'Found {len(tables)} tables in doc: {doc_name}')
            for table_idx, table in enumerate(tables, 1):
                table_id = table.get('id')
                table_name = table.get('name', 'Unnamed Table')
                try:
                    logger.info(f'  [{table_idx}/{len(tables)}] Extracting rows for table: {table_name} ({table_id})')
                    rows_response = coda_api.get_table_rows(doc_id, table_id)
                    table_data = {
                        'table_id': table_id,
                        'table_name': table_name,
                        'doc_id': doc_id,
                        'doc_name': doc_name,
                        'columns': table.get('columns', []),
                        'rows': rows_response.get('items', [])
                    }
                    filename = f"{doc_id}_table_{table_id}.json"
                    file_path = output_path / filename
                    with open(file_path, 'w', encoding='utf-8') as f:
                        json.dump(table_data, f, ensure_ascii=False, indent=2)
                    logger.info(f'  Saved table data to {file_path}')
                    total_tables += 1
                except Exception as e:
                    logger.error(f'  Error extracting table {table_name} ({table_id}) in doc {doc_name} ({doc_id}): {str(e)}')
                    total_errors += 1
        except Exception as e:
            logger.error(f'Error processing doc {doc_id}: {str(e)}')
            total_errors += 1
    logger.info(f'Extraction phase completed: {total_pages} pages, {total_tables} tables, {total_errors} errors')
    return len(doc_ids)

def main():
    parser = argparse.ArgumentParser(description='Extract content from Coda docs')
    parser.add_argument('--doc-ids', nargs='+', help='Specific doc IDs to extract')
    parser.add_argument('--page-ids', nargs='+', help='Specific page IDs to extract')
    parser.add_argument('--output-dir', default='./data/raw', help='Output directory for raw data')
    args = parser.parse_args()
    try:
        coda_api = CodaAPI()
        num_docs = extract_docs(coda_api, args.doc_ids, args.page_ids, args.output_dir)
        logger.info(f'Successfully processed {num_docs} docs')
    except Exception as e:
        logger.error(f'Error: {str(e)}')
        return 1
    return 0

if __name__ == '__main__':
    exit(main()) 
