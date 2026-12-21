"""Debug helper: the SQL that psycopg would send, with the parameters filled in.

From the debugger's console, paused where a query runs, pass what `execute` gets:

    print(render_sql(connection, CANDIDATE_QUERY, params))

The result can be pasted into psql (`make db-psql`) and run as it is.
"""

from typing import Any

from psycopg import ClientCursor, Connection
from psycopg.abc import Params, Query


def render_sql(connection: Connection[Any], query: Query, params: Params | None = None) -> str:
    """The statement with its values quoted in, as psycopg's client-side binding writes it.

    Only renders the text; nothing is run. Long values, such as embedding vectors, are kept
    whole, so the statement gives the same result in psql.
    """
    return ClientCursor(connection).mogrify(query, params)
