from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.decision_table_in import DecisionTableIn
from ...models.decision_table_out import DecisionTableOut
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs(
    id: int,
    *,
    body: DecisionTableIn,
) -> dict[str, Any]:
    headers: dict[str, Any] = {}

    _kwargs: dict[str, Any] = {
        "method": "put",
        "url": "/api/v1/domains/{id}/decision-table".format(
            id=quote(str(id), safe=""),
        ),
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = DecisionTableOut.from_dict(response.json())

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
) -> Response[DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel]]:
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
    body: DecisionTableIn,
) -> Response[DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel]]:
    """Set decision table

     Declares the domain's Decision Table: the outcomes a decision can take, each with a label (your
    word, served as written), a precedence order, whether it permits the action, and the data values
    that denote it. Exactly one row is the default (ladder mode). This is the only writer of the table;
    it is marked applied='confirmed'. Echoed on domains.get, platforms.status and the query response.
    Violations return 400.

    Args:
        id (int): Resource ID
        body (DecisionTableIn):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        body=body,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    body: DecisionTableIn,
) -> DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Set decision table

     Declares the domain's Decision Table: the outcomes a decision can take, each with a label (your
    word, served as written), a precedence order, whether it permits the action, and the data values
    that denote it. Exactly one row is the default (ladder mode). This is the only writer of the table;
    it is marked applied='confirmed'. Echoed on domains.get, platforms.status and the query response.
    Violations return 400.

    Args:
        id (int): Resource ID
        body (DecisionTableIn):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
        body=body,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    body: DecisionTableIn,
) -> Response[DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel]]:
    """Set decision table

     Declares the domain's Decision Table: the outcomes a decision can take, each with a label (your
    word, served as written), a precedence order, whether it permits the action, and the data values
    that denote it. Exactly one row is the default (ladder mode). This is the only writer of the table;
    it is marked applied='confirmed'. Echoed on domains.get, platforms.status and the query response.
    Violations return 400.

    Args:
        id (int): Resource ID
        body (DecisionTableIn):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
        body=body,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    *,
    client: AuthenticatedClient | Client,
    body: DecisionTableIn,
) -> DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Set decision table

     Declares the domain's Decision Table: the outcomes a decision can take, each with a label (your
    word, served as written), a precedence order, whether it permits the action, and the data values
    that denote it. Exactly one row is the default (ladder mode). This is the only writer of the table;
    it is marked applied='confirmed'. Echoed on domains.get, platforms.status and the query response.
    Violations return 400.

    Args:
        id (int): Resource ID
        body (DecisionTableIn):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DecisionTableOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            client=client,
            body=body,
        )
    ).parsed
