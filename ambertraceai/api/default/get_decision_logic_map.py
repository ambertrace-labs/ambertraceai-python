from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.decision_logic_map_out import DecisionLogicMapOut
from ...models.payment_required_error import PaymentRequiredError
from ...models.validation_error_model import ValidationErrorModel
from ...types import Response


def _get_kwargs(
    id: int,
) -> dict[str, Any]:

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/api/v1/platforms/{id}/decision-logic-map".format(
            id=quote(str(id), safe=""),
        ),
    }

    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    if response.status_code == 200:
        response_200 = DecisionLogicMapOut.from_dict(response.json())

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
) -> Response[DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel]]:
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
) -> Response[DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel]]:
    """Get decision-logic map

     Returns a DAG (directed acyclic graph) of the platform's decision logic: classifiers, verdicts, and
    declared outcomes as nodes, with dependency edges and live fire-rates computed at build time.
    Unreachable declared outcomes are highlighted with the reason (no verdict, all verdicts dangling,
    all verdicts dead on sample data). Requires a completed build; returns 404 when no report is
    available.

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    id: int,
    *,
    client: AuthenticatedClient | Client,
) -> DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get decision-logic map

     Returns a DAG (directed acyclic graph) of the platform's decision logic: classifiers, verdicts, and
    declared outcomes as nodes, with dependency edges and live fire-rates computed at build time.
    Unreachable declared outcomes are highlighted with the reason (no verdict, all verdicts dangling,
    all verdicts dead on sample data). Requires a completed build; returns 404 when no report is
    available.

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return sync_detailed(
        id=id,
        client=client,
    ).parsed


async def asyncio_detailed(
    id: int,
    *,
    client: AuthenticatedClient | Client,
) -> Response[DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel]]:
    """Get decision-logic map

     Returns a DAG (directed acyclic graph) of the platform's decision logic: classifiers, verdicts, and
    declared outcomes as nodes, with dependency edges and live fire-rates computed at build time.
    Unreachable declared outcomes are highlighted with the reason (no verdict, all verdicts dangling,
    all verdicts dead on sample data). Requires a completed build; returns 404 when no report is
    available.

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel]]
    """

    kwargs = _get_kwargs(
        id=id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    id: int,
    *,
    client: AuthenticatedClient | Client,
) -> DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel] | None:
    """Get decision-logic map

     Returns a DAG (directed acyclic graph) of the platform's decision logic: classifiers, verdicts, and
    declared outcomes as nodes, with dependency edges and live fire-rates computed at build time.
    Unreachable declared outcomes are highlighted with the reason (no verdict, all verdicts dangling,
    all verdicts dead on sample data). Requires a completed build; returns 404 when no report is
    available.

    Args:
        id (int): Resource ID

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DecisionLogicMapOut | PaymentRequiredError | list[ValidationErrorModel]
    """

    return (
        await asyncio_detailed(
            id=id,
            client=client,
        )
    ).parsed
