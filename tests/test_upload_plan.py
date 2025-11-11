import json

from upload_to_outline import build_upload_plan


def test_build_upload_plan_prefers_manifest(tmp_path):
    markdown_a = tmp_path / 'doc_page_a.md'
    markdown_b = tmp_path / 'doc_page_b.md'
    markdown_a.write_text('# Page A\nContent', encoding='utf-8')
    markdown_b.write_text('# Page B\nContent', encoding='utf-8')

    manifest = [
        {
            'doc_id': 'doc',
            'doc_name': 'Doc',
            'page_id': 'page-b',
            'page_name': 'Page B',
            'parent_page_id': 'page-a',
            'order': 2,
            'file_name': markdown_b.name,
        },
        {
            'doc_id': 'doc',
            'doc_name': 'Doc',
            'page_id': 'page-a',
            'page_name': 'Page A',
            'parent_page_id': None,
            'order': 1,
            'file_name': markdown_a.name,
        },
    ]
    (tmp_path / 'doc_pages_manifest.json').write_text(
        json.dumps(manifest),
        encoding='utf-8'
    )

    plan = build_upload_plan(tmp_path)

    assert [entry['page_id'] for entry in plan] == ['page-a', 'page-b']
    assert plan[0]['depth'] == 0
    assert plan[1]['depth'] == 1
    assert plan[1]['parent_page_id'] == 'page-a'


def test_build_upload_plan_falls_back_to_glob(tmp_path):
    markdown = tmp_path / 'lonely.md'
    markdown.write_text('# Lonely', encoding='utf-8')

    plan = build_upload_plan(tmp_path)

    assert len(plan) == 1
    assert plan[0]['file_path'] == markdown
    assert plan[0]['page_name'] is None
