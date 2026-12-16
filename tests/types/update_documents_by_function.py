from meilisearch import Client


def check_update_documents_by_function(client: Client) -> None:
    client.update_documents_by_function("movies", {"function": "doc.title = doc.title.to_upper()"})
    client.update_documents_by_function(
        "movies",
        {
            "function": "doc.rank = doc.rank * context.factor",
            "filter": "genre = horror",
            "context": {"factor": 2},
        },
    )
