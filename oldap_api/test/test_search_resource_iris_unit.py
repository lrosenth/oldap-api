"""HTTP parsing of candidate-restricted searches without external services."""
import pytest
from flask import Flask

from oldap_api.views.instance_views import parse_text_search_request


@pytest.mark.parametrize('candidates', [[], ['demo:first', 'https://example.org/second', 'demo:first']])
@pytest.mark.parametrize('count', [False, True])
def test_post_candidates_survive_parsing_without_a_class(candidates, count):
    with Flask(__name__).test_request_context('/data/search/demo', method='POST', json={
        'resourceIris': candidates, 'countOnly': count, 'limit': 48, 'offset': 48,
    }):
        params, error = parse_text_search_request()
    assert error is None
    assert [str(iri) for iri in params['resourceIris']] == list(dict.fromkeys(candidates))
    assert params['countOnly'] is count
    assert params['limit'] == 48 and params['offset'] == 48


@pytest.mark.parametrize('value', [None, 'demo:first', {}, [None], [False], [''], ['not an iri'], ['urn:uuid:x>'], ['demo:first'] * 10001])
def test_invalid_candidates_are_bad_requests(value):
    with Flask(__name__).test_request_context('/data/search/demo', method='POST', json={
        'resClass': 'demo:Record', 'resourceIris': value,
    }):
        params, error = parse_text_search_request()
    assert params is None
    assert error[1] == 400


def test_get_does_not_silently_ignore_candidates():
    with Flask(__name__).test_request_context('/data/search/demo?resClass=demo:Record&resourceIris=demo:first'):
        params, error = parse_text_search_request()
    assert params is None and error[1] == 400


def test_absent_candidates_keep_existing_request_shape():
    with Flask(__name__).test_request_context('/data/search/demo', method='POST', json={'resClass': 'demo:Record'}):
        params, error = parse_text_search_request()
    assert error is None and 'resourceIris' not in params
