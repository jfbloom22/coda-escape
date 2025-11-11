from extract_from_coda import build_parent_lookup, render_page_markdown


def test_build_parent_lookup_handles_nested_children():
    pages = [
        {'id': 'root', 'children': [{'id': 'child'}]},
        {'id': 'child', 'children': [{'id': 'grandchild'}]},
        {'id': 'grandchild', 'children': []},
    ]

    lookup = build_parent_lookup(pages)

    assert lookup['root'] is None
    assert lookup['child'] == 'root'
    assert lookup['grandchild'] == 'child'


class FakeCodaAPI:
    def __init__(self, html=None, markdown=None, doc_html=None):
        self.html = html
        self.markdown = markdown
        self.doc_html = doc_html
        self.fail_html = False

    def export_page_content(self, doc_id, page_id, output_format='html'):
        if output_format == 'html':
            if self.fail_html:
                raise RuntimeError('html export failed')
            if self.html is None:
                raise RuntimeError('no html available')
            return self.html
        if self.markdown is None:
            raise RuntimeError('no markdown available')
        return self.markdown

    def export_doc_content(self, doc_id, output_format='html'):
        if self.doc_html is None:
            raise RuntimeError('doc export failed')
        return self.doc_html


def test_render_page_markdown_prefers_html_conversion():
    api = FakeCodaAPI(html='<h1>Title</h1><p>Body</p>')

    markdown = render_page_markdown(api, 'doc', 'page')

    assert '# Title' in markdown
    assert 'Body' in markdown


def test_render_page_markdown_falls_back_to_doc_html():
    api = FakeCodaAPI(doc_html='<h1>Doc Title</h1><p>Body</p>')
    api.fail_html = True

    markdown = render_page_markdown(api, 'doc', 'page')

    assert '# Doc Title' in markdown
