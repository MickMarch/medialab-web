from typing import Annotated

from fastapi import Depends, Request

from medialab_web.auth import Visitor, require_session
from medialab_web.client import OrchestratorClient


def get_client(
    visitor: Annotated[Visitor, Depends(require_session)], request: Request
) -> OrchestratorClient:
    """The gateway client, for whoever looks at the page."""
    client: OrchestratorClient = request.app.state.client
    return client.for_person(visitor.session)


def get_service_client(request: Request) -> OrchestratorClient:
    """The gateway client before anybody signed in."""
    return request.app.state.client
