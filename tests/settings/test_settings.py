import pytest

from meilisearch.models.embedders import OpenAiEmbedder, UserProvidedEmbedder


@pytest.fixture
def new_settings(new_embedders):
    return {
        "rankingRules": ["typo", "words"],
        "searchableAttributes": ["title", "overview"],
        "embedders": new_embedders,
    }


DEFAULT_RANKING_RULES = [
    "words",
    "typo",
    "proximity",
    "attributeRank",
    "sort",
    "wordPosition",
    "exactness",
]

DEFAULT_TYPO_TOLERANCE = {
    "enabled": True,
    "minWordSizeForTypos": {
        "oneTypo": 5,
        "twoTypos": 9,
    },
    "disableOnWords": [],
    "disableOnAttributes": [],
}


def test_get_settings_default(empty_index):
    """Tests getting all settings by default."""
    response = empty_index().get_settings()
    for rule in DEFAULT_RANKING_RULES:
        assert rule in response["rankingRules"]
    for typo, value in DEFAULT_TYPO_TOLERANCE.items():
        assert typo in response["typoTolerance"]
        assert value == response["typoTolerance"][typo]
    assert response["distinctAttribute"] is None
    assert response["searchableAttributes"] == ["*"]
    assert response["displayedAttributes"] == ["*"]
    assert response["stopWords"] == []
    assert response["synonyms"] == {}


def test_update_settings(new_settings, empty_index):
    """Tests updating some settings."""
    index = empty_index()
    response = index.update_settings(new_settings)
    update = index.wait_for_task(response.task_uid)
    assert update.status == "succeeded"
    response = index.get_settings()
    for rule in new_settings["rankingRules"]:
        assert rule in response["rankingRules"]
    assert response["distinctAttribute"] is None
    for attribute in new_settings["searchableAttributes"]:
        assert attribute in response["searchableAttributes"]
    assert response["displayedAttributes"] == ["*"]
    assert response["stopWords"] == []
    assert response["synonyms"] == {}
    assert isinstance(response["embedders"]["default"], UserProvidedEmbedder)
    assert isinstance(response["embedders"]["open_ai"], OpenAiEmbedder)


def test_update_settings_remove_embedder(empty_index):
    """Tests removing one embedder by setting it to None."""
    index = empty_index()
    embedder = {"source": "userProvided", "dimensions": 3}
    response = index.update_settings({"embedders": {"first": embedder, "second": embedder}})
    index.wait_for_task(response.task_uid, raise_on_failure=True)

    response = index.update_settings({"embedders": {"first": None}})
    index.wait_for_task(response.task_uid, raise_on_failure=True)

    assert list(index.get_settings()["embedders"]) == ["second"]


def test_reset_settings(new_settings, empty_index):
    """Tests resetting all the settings to their default value."""
    index = empty_index()
    # Update settings first
    response = index.update_settings(new_settings)
    update = index.wait_for_task(response.task_uid)
    assert update.status == "succeeded"
    # Check the settings have been correctly updated
    response = index.get_settings()
    for rule in new_settings["rankingRules"]:
        assert rule in response["rankingRules"]
    assert response["distinctAttribute"] is None
    for attribute in new_settings["searchableAttributes"]:
        assert attribute in response["searchableAttributes"]
    assert response["displayedAttributes"] == ["*"]
    assert response["stopWords"] == []
    assert response["synonyms"] == {}
    # Check the reset of the settings
    response = index.reset_settings()
    update = index.wait_for_task(response.task_uid)
    assert update.status == "succeeded"
    response = index.get_settings()
    for rule in DEFAULT_RANKING_RULES:
        assert rule in response["rankingRules"]
    for typo, value in DEFAULT_TYPO_TOLERANCE.items():
        assert typo in response["typoTolerance"]
        assert value == response["typoTolerance"][typo]
    assert response["distinctAttribute"] is None
    assert response["displayedAttributes"] == ["*"]
    assert response["searchableAttributes"] == ["*"]
    assert response["stopWords"] == []
    assert response["synonyms"] == {}
    assert response["embedders"] == {}
