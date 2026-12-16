import datetime
from copy import deepcopy

import pytest

import meilisearch
from meilisearch.errors import MeilisearchApiError
from tests import BASE_URL


def test_generate_tenant_token_with_search_rules(get_private_key, index_with_documents):
    """Tests create a tenant token with only search rules."""
    index_with_documents()
    client = meilisearch.Client(BASE_URL, get_private_key.key)

    token = client.generate_tenant_token(api_key_uid=get_private_key.uid, search_rules=["*"])

    token_client = meilisearch.Client(BASE_URL, token)
    response = token_client.index("indexUID").search("", {"limit": 5})
    assert isinstance(response, dict)
    assert len(response["hits"]) == 5
    assert response["query"] == ""


def test_generate_tenant_token_with_search_rules_on_one_index(get_private_key, empty_index):
    """Tests create a tenant token with search rules set for one index."""
    empty_index()
    empty_index("tenant_token")
    client = meilisearch.Client(BASE_URL, get_private_key.key)

    token = client.generate_tenant_token(api_key_uid=get_private_key.uid, search_rules=["indexUID"])

    token_client = meilisearch.Client(BASE_URL, token)
    response = token_client.index("indexUID").search("")
    assert isinstance(response, dict)
    assert response["query"] == ""
    with pytest.raises(MeilisearchApiError):
        response = token_client.index("tenant_token").search("")


def test_generate_tenant_token_with_api_key(client, get_private_key, empty_index):
    """Tests create a tenant token with search rules and an api key."""
    empty_index()
    token = client.generate_tenant_token(
        api_key_uid=get_private_key.uid,
        search_rules=["*"],
        api_key=get_private_key.key,
    )

    token_client = meilisearch.Client(BASE_URL, token)
    response = token_client.index("indexUID").search("")
    assert isinstance(response, dict)
    assert response["query"] == ""


def test_generate_tenant_token_no_api_key(client, get_private_key):
    # Make a copy of the client so we don't change the value in the session scoped fixture as this
    # would affect other tests.
    client_copy = deepcopy(client)
    client_copy.config.api_key = None
    with pytest.raises(ValueError) as exc:
        client_copy.generate_tenant_token(
            api_key_uid=get_private_key.uid,
            search_rules=["*"],
        )

    assert "An api key is required" in str(exc.value)


def test_generate_tenant_token_with_expires_at(client, get_private_key, empty_index):
    """Tests create a tenant token with search rules and expiration date."""
    empty_index()
    client = meilisearch.Client(BASE_URL, get_private_key.key)
    tomorrow = datetime.datetime.now(tz=datetime.timezone.utc) + datetime.timedelta(days=1)

    token = client.generate_tenant_token(
        api_key_uid=get_private_key.uid, search_rules=["*"], expires_at=tomorrow
    )

    token_client = meilisearch.Client(BASE_URL, token)
    response = token_client.index("indexUID").search("")
    assert isinstance(response, dict)
    assert response["query"] == ""


def test_generate_tenant_token_with_naive_expires_at_is_utc(get_private_key):
    """A naive expires_at is treated as UTC, like the same aware UTC datetime."""
    client = meilisearch.Client(BASE_URL, get_private_key.key)
    aware = datetime.datetime.now(tz=datetime.timezone.utc) + datetime.timedelta(days=1)
    naive = aware.replace(tzinfo=None)

    naive_token = client.generate_tenant_token(
        api_key_uid=get_private_key.uid, search_rules=["*"], expires_at=naive
    )
    aware_token = client.generate_tenant_token(
        api_key_uid=get_private_key.uid, search_rules=["*"], expires_at=aware
    )

    assert naive_token == aware_token


def test_generate_tenant_token_with_naive_expires_at_in_the_past(get_private_key):
    """A naive expires_at in the past raises a ValueError, not a TypeError."""
    client = meilisearch.Client(BASE_URL, get_private_key.key)
    yesterday = datetime.datetime.now(tz=datetime.timezone.utc).replace(
        tzinfo=None
    ) - datetime.timedelta(days=1)

    with pytest.raises(ValueError, match="in the future"):
        client.generate_tenant_token(
            api_key_uid=get_private_key.uid, search_rules=["*"], expires_at=yesterday
        )


def test_generate_tenant_token_with_empty_search_rules_in_list(get_private_key):
    """Tests create a tenant token without search rules."""
    client = meilisearch.Client(BASE_URL, get_private_key.key)

    with pytest.raises(ValueError):
        client.generate_tenant_token(api_key_uid=get_private_key.uid, search_rules=[""])


def test_generate_tenant_token_without_search_rules_in_list(get_private_key):
    """Tests create a tenant token without search rules."""
    client = meilisearch.Client(BASE_URL, get_private_key.key)

    with pytest.raises(ValueError):
        client.generate_tenant_token(api_key_uid=get_private_key.uid, search_rules=[])


def test_generate_tenant_token_without_search_rules_in_dict(get_private_key):
    """Tests create a tenant token without search rules."""
    client = meilisearch.Client(BASE_URL, get_private_key.key)

    with pytest.raises(ValueError):
        client.generate_tenant_token(api_key_uid=get_private_key.uid, search_rules={})


def test_generate_tenant_token_with_empty_search_rules_in_dict(get_private_key):
    """Tests create a tenant token without search rules."""
    client = meilisearch.Client(BASE_URL, get_private_key.key)

    with pytest.raises(TypeError):
        client.generate_tenant_token(api_key_uid=get_private_key.uid, search_rules={""})


def test_generate_tenant_token_with_bad_expires_at(client, get_private_key):
    """Tests create a tenant token with a bad expires at."""
    client = meilisearch.Client(BASE_URL, get_private_key.key)

    yesterday = datetime.datetime.now(tz=datetime.timezone.utc) + datetime.timedelta(days=-1)

    with pytest.raises(ValueError):
        client.generate_tenant_token(
            api_key_uid=get_private_key.uid, search_rules=["*"], expires_at=yesterday
        )


def test_generate_tenant_token_with_no_api_key(client):
    """Tests create a tenant token with no api key."""
    client = meilisearch.Client(BASE_URL)

    with pytest.raises(TypeError):
        client.generate_tenant_token(search_rules=["*"])


def test_generate_tenant_token_with_no_uid(client, get_private_key):
    """Tests create a tenant token with no uid."""
    client = meilisearch.Client(BASE_URL, get_private_key.key)

    with pytest.raises(ValueError):
        client.generate_tenant_token(api_key_uid=None, search_rules=["*"])
