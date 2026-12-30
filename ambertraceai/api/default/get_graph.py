from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.graph_nodes_response import GraphNodesResponse
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import UNSET, Response, Unset


def _get_kwargs(
    id: int,
    *,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    node_type: None | str | Unset = UNSET,
    relation_type: None | str | Unset = UNSET,
) -> dict[str, Any]:

    params: dict[str, Any] = {}

    params["limit"] = limit

    params["offset"] = offset

    json_node_type: None | str | Unset
    if isinstance(node_type, Unset):
        json_node_type = UNSET
    else:
        json_node_type = node_type
    params["node_type"] = json_node_type

    json_relation_type: None | str | Unset
    if isinstance(relation_type, Unset):
        json_relation_type = UNSET
    else:
        json_relation_type = relation_type
    params["relation_type"] = json_relation_type

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/platforms/{id}/graph".format(
            id=quote(str(id), safe=""),
        ),
        "params": params,
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = GraphNodesResponse.from_dict(response.json())

        return response_200

    if response.status_code == 402:
        response_402 = PaymentRequiredError.from_dict(response.json())

        return response_402

    if response.status_code == 422:
        response_422 = []
        _response_422 = response.json()
        for response_422_item_data in _response_422:
            response_422_item = ValidationErrorModel.from_dict(response_422_item_data)

            response_422.append(response_422_item)

        return response_422

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> Response[GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    node_type: None | str | Unset = UNSET,
    relation_type: None | str | Unset = UNSET,
) -> Response[GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel]]:
    """Get knowledge graph

     Returns nodes and edges from the platform's knowledge graph. Supports pagination and filtering by
    node_type and relation_type. Edges are limited to 500 per request.

    Args:
        id (int): Resource ID
        limit (int | Unset):  Default: 50.
        offset (int | Unset):  Default: 0.
        node_type (None | str | Unset):
        relation_type (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        limit=limit,
        offset=offset,
        node_type=node_type,
        relation_type=relation_type,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    node_type: None | str | Unset = UNSET,
    relation_type: None | str | Unset = UNSET,
) -> GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get knowledge graph

     Returns nodes and edges from the platform's knowledge graph. Supports pagination and filtering by
    node_type and relation_type. Edges are limited to 500 per request.

    Args:
        id (int): Resource ID
        limit (int | Unset):  Default: 50.
        offset (int | Unset):  Default: 0.
        node_type (None | str | Unset):
        relation_type (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
        limit=limit,
        offset=offset,
        node_type=node_type,
        relation_type=relation_type,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    node_type: None | str | Unset = UNSET,
    relation_type: None | str | Unset = UNSET,
) -> Response[GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel]]:
    """Get knowledge graph

     Returns nodes and edges from the platform's knowledge graph. Supports pagination and filtering by
    node_type and relation_type. Edges are limited to 500 per request.

    Args:
        id (int): Resource ID
        limit (int | Unset):  Default: 50.
        offset (int | Unset):  Default: 0.
        node_type (None | str | Unset):
        relation_type (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        limit=limit,
        offset=offset,
        node_type=node_type,
        relation_type=relation_type,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    limit: int | Unset = 50,
    offset: int | Unset = 0,
    node_type: None | str | Unset = UNSET,
    relation_type: None | str | Unset = UNSET,
) -> GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get knowledge graph

     Returns nodes and edges from the platform's knowledge graph. Supports pagination and filtering by
    node_type and relation_type. Edges are limited to 500 per request.

    Args:
        id (int): Resource ID
        limit (int | Unset):  Default: 50.
        offset (int | Unset):  Default: 0.
        node_type (None | str | Unset):
        relation_type (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        GraphNodesResponse | PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            client=client,
            limit=limit,
            offset=offset,
            node_type=node_type,
            relation_type=relation_type,
        )
    ).parsed
